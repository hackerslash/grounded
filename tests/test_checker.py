import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from grounded import check
from grounded.checker import extract_facts, has_negation, split_claims

ROOT = Path(__file__).resolve().parent.parent
POLICY_PATH = ROOT / "cases" / "policy.txt"
POLICY = POLICY_PATH.read_text(encoding="utf-8")
CASES = json.loads((ROOT / "cases" / "cases.json").read_text(encoding="utf-8"))


class CheckerTests(unittest.TestCase):
    def test_labelled_cases(self):
        for case in CASES:
            with self.subTest(id=case["id"]):
                result = check(POLICY, case["answer"], case.get("required_facts"))
                actual = [claim["verdict"] for claim in result["claims"]]
                expected = case["expected_claims"]
                details = "\n".join(
                    f"{claim['claim']} | expected {expected[index] if index < len(expected) else 'no claim'}, "
                    f"got {claim['verdict']} ({claim['coverage']:.2f}) | "
                    f"{claim['reason']} | Evidence: {claim['evidence']}"
                    for index, claim in enumerate(result["claims"])
                )
                diagnostics = f"{case['answer']}\n{details}"
                self.assertEqual(actual, expected, diagnostics)
                self.assertEqual(result["overall"], case["expected_overall"], diagnostics)
                self.assertEqual(result["missing"], case.get("expected_missing", []), diagnostics)

    def test_additions_absent_from_policy(self):
        examples = (
            ("Items can be returned within 30 days of delivery and refunds are instant.", "instant"),
            ("Weekend deliveries are available everywhere.", "everywhere"),
            ("The store accepts credit cards, debit cards and PayPal.", "paypal"),
        )
        for answer, term in examples:
            with self.subTest(term=term):
                claim, = check(POLICY, answer)["claims"]
                self.assertEqual(claim["verdict"], "PARTIAL")
                self.assertIn(term, claim["reason"])

    def test_split_claims(self):
        self.assertEqual(
            split_claims("Customers pay return shipping, and refunds use the original payment method."),
            ["Customers pay return shipping", "refunds use the original payment method."],
        )
        self.assertEqual(
            split_claims("A is true, and B is also true."),
            ["A is true, and B is also true."],
        )
        self.assertEqual(
            split_claims("Return it unused and unopened."),
            ["Return it unused and unopened."],
        )

    def test_abbreviations_stay_with_the_claim(self):
        answer = "Refunds are issued within 5-7 business days e.g. to your card."
        claim, = check(POLICY, answer)["claims"]
        self.assertEqual(claim["claim"], answer)
        self.assertEqual(claim["verdict"], "SUPPORTED")
        self.assertEqual(
            split_claims("We ship to the U.S. only, i.e. domestic addresses. Returns are accepted."),
            ["We ship to the U.S. only, i.e. domestic addresses.", "Returns are accepted."],
        )

    def test_negation_needs_three_shared_words(self):
        claim, = check("Gift cards are non-refundable.", "Refundable.")["claims"]
        self.assertEqual(claim["coverage"], 1.0)
        self.assertEqual(claim["verdict"], "PARTIAL")

    def test_fact_conflicts_need_three_shared_words(self):
        claim, = check("Items weigh 50.", "Items weigh 60.")["claims"]
        self.assertEqual(claim["verdict"], "PARTIAL")

    def test_lower_coverage_restrictions_override_general_support(self):
        examples = (
            ("Sale items can be returned within 30 days of delivery.", "Sale items are final sale"),
            ("Gift cards can be returned within 30 days of delivery.", "Gift cards are non-refundable"),
            ("Gift cards can be refunded.", "Gift cards are non-refundable"),
            ("Orders of $75 or more qualify for free express shipping.", "Express shipping costs $18"),
        )
        for answer, evidence in examples:
            with self.subTest(answer=answer):
                result = check(POLICY, answer)
                self.assertEqual(result["overall"], "CONTRADICTED")
                self.assertTrue(result["claims"][0]["evidence"].startswith(evidence))

    def test_hotel_policy(self):
        policy = (
            "Rooms must be vacated by 11am. Pets are not allowed. "
            "Breakfast costs $15 per person. Late checkout costs $30."
        )
        examples = (
            ("Pets are allowed.", "Pets are not allowed."),
            ("Breakfast is free.", "Breakfast costs $15 per person."),
            ("Rooms must be vacated by 2pm.", "Rooms must be vacated by 11am."),
        )
        for answer, evidence in examples:
            with self.subTest(answer=answer):
                claim, = check(policy, answer)["claims"]
                self.assertEqual(claim["verdict"], "CONTRADICTED")
                self.assertEqual(claim["evidence"], evidence)
        self.assertNotEqual(check(policy, "Breakfast is not free.")["overall"], "CONTRADICTED")
        self.assertEqual(extract_facts("Check out by 11:00 a.m."), {"time": {"11:00"}})

    def test_equivalent_clock_times_match(self):
        reference = "Rooms must be vacated by 11am."
        for time in ("11 a.m.", "11:00 AM.", "11am."):
            with self.subTest(time=time):
                claim, = check(reference, f"Rooms must be vacated by {time}")["claims"]
                self.assertEqual(claim["verdict"], "SUPPORTED")
                self.assertEqual(claim["coverage"], 1.0)

    def test_keep_paid_and_free_offers_separate(self):
        for answer in (
            "Standard shipping costs $8 for orders below $75.",
            "Orders of $75 or more qualify for free standard shipping.",
        ):
            with self.subTest(answer=answer):
                self.assertEqual(check(POLICY, answer)["overall"], "SUPPORTED")

    def test_extract_facts(self):
        self.assertEqual(
            extract_facts("Within 30 days, pay $50 and wait 5-7 business days."),
            {"duration": {"30 days", "5-7 business days"}, "money": {"$50"}},
        )
        self.assertEqual(
            extract_facts("Fifty is outside the word range. Pay five dollars or a 10 percent fee."),
            {"money": {"$5"}, "percentage": {"10%"}},
        )

    def test_free_express_shipping_conflicts_with_its_price(self):
        result = check(POLICY, "Express shipping is free.")
        self.assertEqual(result["overall"], "CONTRADICTED")
        claim, = result["claims"]
        self.assertEqual(claim["evidence"], "Express shipping costs $18 per order.")
        self.assertIn("$0", claim["reason"])
        self.assertIn("$18", claim["reason"])
        self.assertEqual(check(POLICY, "Express shipping costs $18 per order.")["overall"], "SUPPORTED")

    def test_has_negation(self):
        for text in ("cannot be returned", "non-refundable", "It can’t be cancelled.", "final sale"):
            with self.subTest(text=text):
                self.assertTrue(has_negation(text))
        self.assertFalse(has_negation("Use the original payment method."))

    def test_explains_changed_return_window(self):
        claim = check(POLICY, "You have 60 days from delivery to return an item.")["claims"][0]
        self.assertIn("60 days", claim["reason"])
        self.assertIn("30 days", claim["reason"])

    def test_equal_coverage_uses_first_policy_sentence(self):
        result = check("Returns are free. Returns are available.", "Returns.")
        self.assertEqual(result["claims"][0]["evidence"], "Returns are free.")

    def test_threshold_uses_unrounded_coverage(self):
        shared = " ".join(f"term{index}x" for index in range(16))
        extra = " ".join(f"extra{index}x" for index in range(7))
        claim = check(shared, f"{shared} {extra}")["claims"][0]
        self.assertEqual(claim["coverage"], 0.70)
        self.assertEqual(claim["verdict"], "PARTIAL")

    def test_empty_reference(self):
        result = check("", "Returns are available.")
        self.assertEqual(result["overall"], "UNSUPPORTED")
        self.assertEqual(result["claims"][0]["evidence"], "")

    def test_partial_overall_without_a_fully_supported_claim(self):
        result = check(POLICY, "Weekend deliveries are available everywhere. Our mascot is a dragon.")
        self.assertEqual([claim["verdict"] for claim in result["claims"]], ["PARTIAL", "UNSUPPORTED"])
        self.assertEqual(result["overall"], "PARTIAL")

    def test_ignore_greetings_but_keep_policy_claims(self):
        self.assertEqual(check(POLICY, "Hello! Thanks for reaching out.")["claims"], [])
        answer = "Hi, express shipping costs $18 per order. Hello Kitty backpacks are free."
        result = check(POLICY, answer)
        self.assertEqual(
            [claim["claim"] for claim in result["claims"]],
            ["express shipping costs $18 per order.", "Hello Kitty backpacks are free."],
        )
        self.assertEqual(result["overall"], "MIXED")
        self.assertEqual(split_claims("Our tracking email says hello!"), ["Our tracking email says hello!"])

    def test_ignore_pleasantries_before_supported_claims(self):
        examples = (
            ("Hi there, ", "refunds are issued to the original payment method within 5-7 business days after we receive the item."),
            ("Good news! ", "Items can be returned within 30 days of delivery."),
        )
        for prefix, claim in examples:
            with self.subTest(prefix=prefix):
                self.assertEqual(check(POLICY, prefix + claim), check(POLICY, claim))

    def test_cli_json(self):
        for case_id, expected_status in (("supported", 0), ("in_between", 1)):
            with self.subTest(id=case_id), tempfile.TemporaryDirectory() as directory:
                case = next(case for case in CASES if case["id"] == case_id)
                answer_path = Path(directory) / "answer.txt"
                answer_path.write_text(case["answer"], encoding="utf-8")
                process = subprocess.run(
                    [
                        sys.executable, "-m", "grounded", "--ref", str(POLICY_PATH),
                        "--answer-file", str(answer_path), "--require", "receipt", "--json",
                    ],
                    cwd=ROOT, capture_output=True, text=True, check=False,
                )
                self.assertEqual(process.returncode, expected_status, process.stderr)
                self.assertEqual(json.loads(process.stdout), check(POLICY, case["answer"], ["receipt"]))

    @unittest.expectedFailure
    def test_paraphrased_return_window(self):
        # Word overlap misses the paraphrase, and a month does not map to 30 days.
        result = check(POLICY, "You have a month to send it back.")
        self.assertEqual(result["claims"][0]["verdict"], "SUPPORTED")

    @unittest.expectedFailure
    def test_negated_synonym(self):
        # "Discounted" and "sale" have different tokens, leaving too little overlap.
        result = check(POLICY, "Discounted items are refundable.")
        self.assertEqual(result["claims"][0]["verdict"], "CONTRADICTED")

    @unittest.expectedFailure
    def test_support_across_two_sentences(self):
        # Each policy sentence supports one condition, but the checker picks one.
        reference = "Returned items must be unused. Include the original packaging."
        result = check(reference, "Returned items must be unused and must include their original packaging.")
        self.assertEqual(result["claims"][0]["verdict"], "SUPPORTED")

    @unittest.expectedFailure
    def test_shipping_payer_reversal(self):
        # Overlap identifies the topic. The checker cannot tell which party pays.
        result = check(POLICY, "We also cover the return shipping cost for you.")
        self.assertEqual(result["claims"][0]["verdict"], "CONTRADICTED")
