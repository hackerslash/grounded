"""Score the development and held-out fixtures with the standard library."""

import json
from itertools import zip_longest
from pathlib import Path

from . import check

CASES_DIR = Path(__file__).resolve().parent.parent / "cases"


def rate(numerator, denominator):
    if not denominator:
        return "n/a (0/0)"
    return f"{numerator / denominator:.1%} ({numerator}/{denominator})"


def report(policy, cases):
    print(f"{'Case':<38} {'Expected overall':<17} {'Actual overall':<17} Match")
    print("-" * 80)
    claim_pairs = []
    overall_matches = exact_matches = 0
    for case in cases:
        result = check(policy, case["answer"], case.get("required_facts"))
        expected = case["expected_claims"]
        actual = [claim["verdict"] for claim in result["claims"]]
        overall_match = case["expected_overall"] == result["overall"]
        exact_match = overall_match and expected == actual
        exact_match = exact_match and case.get("expected_missing", []) == result["missing"]
        overall_matches += overall_match
        exact_matches += exact_match
        claim_pairs.extend(zip_longest(expected, actual))
        print(
            f"{case['id']:<38} {case['expected_overall']:<17} "
            f"{result['overall']:<17} {'yes' if exact_match else 'no'}"
        )
        if expected != actual:
            print(f"  Claims expected {', '.join(expected) or 'none'}")
            print(f"  Claims actual   {', '.join(actual) or 'none'}")

    print(f"Overall accuracy  {rate(overall_matches, len(cases))}")
    print(f"Exact case match  {rate(exact_matches, len(cases))}")
    for label in ("CONTRADICTED", "UNSUPPORTED"):
        true_positives = sum(want == got == label for want, got in claim_pairs)
        predicted = sum(got == label for _, got in claim_pairs)
        expected = sum(want == label for want, _ in claim_pairs)
        print(f"{label} precision {rate(true_positives, predicted)}  recall {rate(true_positives, expected)}")


def main():
    policy = (CASES_DIR / "policy.txt").read_text(encoding="utf-8")
    for label, filename in (("Development", "cases.json"), ("Held-out", "held_out.json")):
        print(f"\n{label} cases")
        report(policy, json.loads((CASES_DIR / filename).read_text(encoding="utf-8")))


if __name__ == "__main__":
    main()
