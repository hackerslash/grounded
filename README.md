# Grounded or not

## What it does

Grounded checks whether a support answer is backed by a reference policy, one claim at a time. It returns a verdict, the strongest evidence sentence, and a reason for each claim, and can flag required phrases that are missing.

## Run it

Use Python 3.10+ from the repository root. The checker uses the standard library and runs offline.

```sh
python -m unittest -v
python -m grounded.score
python -m grounded --ref cases/policy.txt --answer "You can return items within 30 days of delivery."
python -m grounded --ref cases/policy.txt --answer "Sure, you can return it." --require "30 days" --require receipt --json
```

Output from the first checker command.

```text
[SUPPORTED   ] 0.86  You can return items within 30 days of delivery.
               ↳ Evidence: Items can be returned within 30 days of delivery.
               ↳ The evidence covers most claim terms and includes every extracted fact.
Overall: SUPPORTED   Missing: none
```

Use `--answer-file` to read an answer from a UTF-8 file. The CLI exits with status `0` for an overall `SUPPORTED` verdict and `1` for other verdicts.

## How it works

1. Split the answer into claims, skip common greetings, and preserve abbreviations such as `e.g.`, `i.e.`, and `U.S.`. Split the policy into sentences and bullet lines.
2. Lowercase and tokenize both texts, drop common words, and apply light suffix stemming.
3. Score each policy sentence by the fraction of unique claim tokens it covers. Use the highest-scoring sentence for support and break ties by policy order.
4. Scan the policy sentences for conflicting numbers, prices, percentages, durations, times of day, and negation. For prices and eligibility, compare the matching subject or action with the surrounding condition accounted for.
5. Apply the rules below in order using unrounded coverage. Any contradiction gives `CONTRADICTED`. All supported claims give `SUPPORTED`, a mix with at least one supported claim gives `MIXED`, and partial claims without a supported claim give `PARTIAL`. All unsupported claims or no claims give `UNSUPPORTED`.
6. For each required phrase, check whether every normalized token appears somewhere in the answer.

| Verdict | Rule |
| --- | --- |
| `CONTRADICTED` | A relevant policy sentence directly conflicts. General matches need coverage ≥ 0.50 and at least three shared terms. Short eligibility claims can match fully on two terms when the subject agrees. A matching price subject lets the checker compare “free” as `$0` against an explicit price. For these narrower checks, the displayed coverage measures the matched subject or eligibility statement. |
| `SUPPORTED` | Coverage ≥ 0.70, every extracted fact appears in the evidence, negation agrees, and every normalized content term appears somewhere in the policy. |
| `PARTIAL` | Coverage ≥ 0.40 and one or more support conditions fail. New content terms, such as “instant” or “PayPal,” appear in the reason. Quantities are handled separately by fact extraction. |
| `UNSUPPORTED` | Coverage < 0.40. |

## Cases

The 27 development cases use a 493-word policy covering returns, shipping, order changes, warranties, payments, and account support. The verdicts below come from running the checker against the policy.

| Case | Answer excerpt | Expected overall | Actual overall |
| --- | --- | --- | --- |
| `supported` | You can return items within 30 days of delivery. You'll… | SUPPORTED | SUPPORTED |
| `unsupported` | We'll email you a free prepaid return label. Our team… | UNSUPPORTED | UNSUPPORTED |
| `in_between` | Refunds go back to your original payment method within… | MIXED | MIXED |
| `contradicts` | You have 60 days from delivery to return an item. | CONTRADICTED | CONTRADICTED |
| `contradicts_negation` | Sale items can be returned for a full refund. | CONTRADICTED | CONTRADICTED |
| `off_topic` | Our flagship store opens at 9am on weekdays. | UNSUPPORTED | UNSUPPORTED |
| `missing_facts` | Sure, you can return it, just send it back to us. | UNSUPPORTED | UNSUPPORTED |
| `standard_delivery` | Standard delivery takes 3-5 business days after dispatch. | SUPPORTED | SUPPORTED |
| `express_delivery` | Express delivery takes 4-6 business days after dispatch. | CONTRADICTED | CONTRADICTED |
| `standard_shipping_fee` | Standard shipping costs eight dollars for orders below… | SUPPORTED | SUPPORTED |
| `express_shipping_fee` | Express shipping costs $25 per order. | CONTRADICTED | CONTRADICTED |
| `missing_parcel_window` | Customers must report a missing parcel within 21 days of… | CONTRADICTED | CONTRADICTED |
| `cancel_window` | Customers can cancel an order within two hours of… | SUPPORTED | SUPPORTED |
| `cancel_shipped` | Orders can be cancelled once they have shipped. | CONTRADICTED | CONTRADICTED |
| `address_change` | Changes to the delivery address require the order number… | SUPPORTED | SUPPORTED |
| `damage_report` | Damage reports must include photos of the packaging and… | SUPPORTED | SUPPORTED |
| `warranty_length` | Manufacturing defects are covered for 24 months from the… | CONTRADICTED | CONTRADICTED |
| `discount` | The welcome promotion gives new customers a 10 percent… | SUPPORTED | SUPPORTED |
| `discount_error` | The welcome promotion gives new customers a 15% discount… | CONTRADICTED | CONTRADICTED |
| `cash_redemption` | Promotional codes can be redeemed for cash. | CONTRADICTED | CONTRADICTED |
| `password_reset` | Password reset links expire after 30 minutes. | SUPPORTED | SUPPORTED |
| `password_reset_error` | Password reset links expire after 45 minutes. | CONTRADICTED | CONTRADICTED |
| `support_response` | Support replies within 2 business days. Call our… | MIXED | MIXED |
| `support_response_and_wrong_discount` | Support replies within 2 business days. The welcome… | CONTRADICTED | CONTRADICTED |
| `unverified_signature_fee` | The carrier may require a signature for deliveries… | PARTIAL | PARTIAL |
| `compound_answer` | Password reset links expire after 30 minutes; support… | SUPPORTED | SUPPORTED |
| `empty_answer` | (blank) | UNSUPPORTED | UNSUPPORTED |

## How I checked my work

The suite checks exact claim verdicts and missing phrases for the development cases, plus splitting, fact extraction, negation, evidence ties, rounding, and CLI JSON and exit statuses. It also covers the manual examples, including three cases where a general policy sentence matches well but a specific restriction or fee contradicts the answer. A separate hotel policy exercises short negation, free pricing, and checkout times. Four expected failures capture paraphrases, synonyms, multi-sentence evidence, and a reversal of who pays return shipping.

In `in_between`, the refund claim is `SUPPORTED`. The shipping claim is `PARTIAL` at 0.50 coverage because the checker recognizes shared words but misses the reversal of who pays. The observed overall verdict is `MIXED`.

The eight held-out answers were labelled against the policy before the first scoring run and kept unchanged for this rerun. The scorer reports them separately and compares both case verdicts and claim verdicts.

| Set | Exact cases | Contradicted precision / recall | Unsupported precision / recall |
| --- | --- | --- | --- |
| Development | 100% (27/27) | 100% / 100% | 100% / 100% |
| Held-out | 75% (6/8) | 100% (2/2) / 66.7% (2/3) | 100% (1/1) / 50% (1/2) |

On the held-out cases, the London pickup claim was marked `PARTIAL` from overlap with ordinary order terms. The accidental-damage claim was marked `SUPPORTED` because the checker missed the meaning of “excludes.”

## Where it gets it wrong

- Paraphrases and synonyms can hide support or contradiction, as with “discounted” versus “sale.” “Discounted items can be returned” comes back `PARTIAL` against the general returns rule because the checker misses the final-sale restriction. The vocabulary check has a few explicit aliases, including “need” for “required” and “go back to” for “return to.”
- Support split over multiple sentences can be missed because the checker picks one.
- Number words are limited to one through twelve. “A month” has no numeric match, and “two weeks” is not converted to “14 days.”
- The thresholds were exercised on the retail and hotel policies. Familiar words can be rearranged into an invented claim and pass the vocabulary check.
- The splitter has a short abbreviation list. Splitting an unfamiliar abbreviation can create tiny fragments that overlap strongly with unrelated policy text. Short fragments without an identifiable subject are less likely to trigger a contradiction.
- Negation and price comparisons use simple subject and condition matching. They can miss equivalent conditions written differently or misread which clause a restriction applies to. The return check treats a matching subject’s “non-refundable” restriction as conflicting with an offer to return it, which can be too broad for exchange-only returns.
- The greeting filter recognizes common leading phrases. Unfamiliar pleasantries can still be counted as claims.

## One thing I'd change

I’d use a small local natural language inference model to match claims to evidence, then apply explicit number and negation checks. The checks would keep differences such as 30 versus 60 days visible when the model finds the sentences similar.

## How I used Codex

I gave Codex the exercise brief and my proposed rules, reviewed its plan, and asked it to implement the checker with a longer policy and more cases. Codex wrote the implementation, tests, and README. I tried my own answers, found cases where it accepted invented details or reported false contradictions, and asked Codex to turn those examples into regressions and add a separate held-out evaluation.

## Where I stopped / time spent

I stopped after checking the CLI, adding regressions for the manual examples, and scoring the held-out cases. The work took place in an initial build and a follow-up after manual testing.
