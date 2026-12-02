# Grounded or not

## What it does

Grounded checks whether a support answer is backed by a reference policy, one claim at a time. It returns a verdict, the strongest evidence sentence, and a reason for each claim, and can flag required phrases that are missing.

## Run it

Use Python 3.10+ from the repository root. The checker uses the standard library and runs offline.

```sh
python -m unittest -v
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

1. Split the answer on sentence boundaries and at qualifying clause joiners. Split the policy into sentences and bullet lines.
2. Lowercase and tokenize both texts, drop common words, and apply light suffix stemming.
3. For each claim, find the policy sentence that covers the highest fraction of its unique tokens. Break ties by policy order.
4. Extract numbers, monetary amounts, percentages, durations, and negation cues from the claim and its evidence.
5. Apply the rules below in order using unrounded coverage. Any contradiction makes the overall result `CONTRADICTED`. Otherwise, all supported claims give `SUPPORTED`, some give `MIXED`, and zero give `UNSUPPORTED`.
6. For each required phrase, check whether every normalized token appears somewhere in the answer.

| Verdict | Rule |
| --- | --- |
| `CONTRADICTED` | Coverage ≥ 0.50 and a claim value conflicts with a policy value of the same kind. A negation mismatch also triggers contradiction at this threshold. |
| `SUPPORTED` | Coverage ≥ 0.70 and all extracted claim facts appear in the evidence. |
| `PARTIAL` | Coverage is at least 0.40 and below 0.70, or coverage is at least 0.70 and a claim fact is missing. |
| `UNSUPPORTED` | Coverage < 0.40. |

## Cases

The 27 cases use a 493-word policy covering returns, shipping, order changes, warranties, payments, and account support. The verdicts below come from running the checker against the policy.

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
| `unverified_signature_fee` | The carrier may require a signature for deliveries… | UNSUPPORTED | UNSUPPORTED |
| `compound_answer` | Password reset links expire after 30 minutes; support… | SUPPORTED | SUPPORTED |
| `empty_answer` | (blank) | UNSUPPORTED | UNSUPPORTED |

## How I checked my work

The suite checks exact claim verdicts and missing phrases for every case, plus splitting, fact extraction, negation, evidence ties, rounding, and CLI JSON and exit statuses. Four expected failures capture paraphrases, synonyms, multi-sentence evidence, and a reversal of who pays return shipping.

In `in_between`, the refund claim is `SUPPORTED`. The shipping claim is `PARTIAL` at 0.50 coverage because the checker recognizes shared words but misses the reversal of who pays. The observed overall verdict is `MIXED`.

## Where it gets it wrong

- Paraphrases and synonyms can hide support or contradiction, as with “discounted” versus “sale.”
- Support split over multiple sentences can be missed because the checker picks one.
- Number words are limited to one through twelve. “A month” has no numeric match, and “two weeks” is not converted to “14 days.”
- Fixed thresholds have been exercised on one policy. Common wording can push unrelated or incomplete evidence above a threshold.
- Simple sentence splitting can break abbreviations such as “e.g.” and “U.S.”
- Negation anywhere in the evidence sentence can trigger contradiction, including negation that applies to a different clause.

## One thing I'd change

I’d use a small local natural language inference model to match claims to evidence, then apply explicit number and negation checks. The checks would keep differences such as 30 versus 60 days visible when the model finds the sentences similar.

## How I used Codex

<!-- Author notes go here. -->

## Where I stopped / time spent

I stopped after verifying the CLI and tests against the extended policy. The commit timestamps span about four minutes from the first code commit through the README.
