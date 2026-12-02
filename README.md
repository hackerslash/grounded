# 🔎 Grounded or not

[![CI](https://github.com/hackerslash/grounded/actions/workflows/ci.yml/badge.svg)](https://github.com/hackerslash/grounded/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)
![Held-out](https://img.shields.io/badge/held--out-6%2F8-yellow)

A support assistant answers customers from a policy document and sometimes adds things the policy never says. Grounded checks each claim in an answer against the policy and says whether it is supported, partly supported, contradicted, or unsupported. Every verdict comes with the policy sentence behind it and a plain-English reason.

It is deterministic, offline, and standard-library Python (3.10+). No API keys, nothing to install.

## ▶️ Run it

```sh
python3 -m unittest -v          # 25 tests
python3 -m grounded.score       # accuracy on development and held-out cases
python3 -m grounded --ref cases/policy.txt --answer "Refunds go back to your original payment method within 5-7 business days. Sale items can be returned within 30 days of delivery, and express shipping is free."
```

```text
[SUPPORTED   ] 0.82  Refunds go back to your original payment method within 5-7 business days.
               ↳ Evidence: Refunds are issued to the original payment method within 5-7 business days after we receive the item.
               ↳ The evidence covers most claim terms and includes every extracted fact.
[CONTRADICTED] 1.00  Sale items can be returned within 30 days of delivery
               ↳ Evidence: Sale items are final sale and cannot be returned.
               ↳ The policy states the opposite for the same subject.
[CONTRADICTED] 1.00  express shipping is free.
               ↳ Evidence: Express shipping costs $18 per order.
               ↳ The claim gives a price of $0, while the policy gives $18.
Overall: CONTRADICTED   Missing: none
```

Options: `--answer-file` reads the answer from a file, `--require "30 days"` (repeatable) flags facts the answer left out, and `--json` prints machine-readable output. The exit status is `0` only when the overall verdict is `SUPPORTED`, so the checker can gate a pipeline.

## ⚙️ How it works

All logic is in [`grounded/checker.py`](grounded/checker.py).

1. **Split** the answer into claims at sentence ends and at `;`, `, and`, and `but`. Leading greetings are dropped, and abbreviations such as `e.g.`, `U.S.`, and `a.m.` are kept intact.
2. **Normalize** both texts: lowercase, drop common words, and strip simple suffixes.
3. **Find evidence**: the policy sentence that covers the largest share of the claim's words.
4. **Look for conflicts** across every policy sentence, not just the best match:
   - **Facts**: money, percentages, durations, clock times, and counts. `60 days` against `30 days` is a conflict, and `eight dollars` matches `$8`.
   - **Price**: "free" is read as `$0` and compared with a stated price for the same item.
   - **Eligibility**: the same subject with opposite negation, such as "Pets are allowed" against "Pets are not allowed".
5. **Flag additions**: content words that appear nowhere in the policy ("instant", "PayPal", "everywhere") stop a claim from being `SUPPORTED`.

| Claim verdict | Rule |
| --- | --- |
| `CONTRADICTED` | A policy sentence conflicts on a fact, a price, or eligibility. |
| `SUPPORTED` | Coverage ≥ 0.70, every fact is present in the evidence, negation agrees, and no added terms. |
| `PARTIAL` | Coverage ≥ 0.40, but a support condition fails. The reason names what is missing or added. |
| `UNSUPPORTED` | Coverage < 0.40. |

The overall verdict is `CONTRADICTED` if any claim is contradicted. Otherwise it is `SUPPORTED` if all claims are supported, `MIXED` if some are, `PARTIAL` if none are supported but some are partial, and `UNSUPPORTED` if none of the claims match the policy.

## ✅ How I checked it

- **27 development cases** ([`cases/cases.json`](cases/cases.json)) against a 493-word retail policy ([`cases/policy.txt`](cases/policy.txt)) that covers returns, shipping, cancellations, warranty, payments, and accounts. They span supported, unsupported, in-between, contradicted numbers and negations, off-topic answers, missing required facts, and an empty answer. The tests check every claim verdict, not just the overall one.
- **8 held-out cases** ([`cases/held_out.json`](cases/held_out.json)), labelled before the first scoring run and not changed since, to measure what the rules were not tuned on.
- **Focused tests** for splitting, fact extraction, negation, price conflicts, clock times, greetings, evidence ties, the CLI, and a second hotel policy.
- **Four expected failures** (`@unittest.expectedFailure`) record known weaknesses instead of hiding them.

| Set | Exact cases | `CONTRADICTED` precision / recall | `UNSUPPORTED` precision / recall |
| --- | --- | --- | --- |
| Development | 27/27 | 11/11 / 11/11 | 5/5 / 5/5 |
| Held-out | 6/8 | 2/2 / 2/3 | 1/1 / 1/2 |

The two held-out misses: an invented London pickup option scored `PARTIAL` because it shares ordinary order words with the policy, and "Accidental damage is covered by the warranty" scored `SUPPORTED` because the checker does not understand "excludes". The perfect development score reflects tuning; the held-out score is the honest one.

## ⚠️ Where it gets it wrong

- **Synonyms and paraphrase.** The checker does not know "discounted" means "sale", so "Discounted items can be returned within 30 days" comes back `SUPPORTED`. "A month" does not match "30 days", and number words stop at twelve.
- **Meaning words** such as "excludes", "only", and "except" are invisible to it.
- **One sentence of support.** A claim backed by two policy sentences together can be missed.
- **Rearranged familiar words** can form an invented claim that passes the added-words check.
- **Hand-tuned rules.** The thresholds and the small alias list ("need" means "required") were tuned on the retail and hotel policies only.
- **Scope of negation.** A restriction can be applied to the wrong clause. A "non-refundable" item is treated as not returnable, which is too strict for exchange-only returns.

## 🔁 One thing I'd change

I'd use a small local natural language inference model to decide whether the evidence supports or contradicts each claim, and keep the fact, price, and negation checks as hard rules on top. The model would handle paraphrase, and the rules would keep a 30-versus-60-day difference visible even when the sentences look alike.

## 🤖 How I used Codex

I gave Codex the exercise brief and my proposed rules, reviewed its plan, and had it build the checker, tests, and README. I then ran a build–review loop: a separate reviewer agent tested the checker with its own answers on new policies and reported failures, such as invented details passing as supported, false contradictions, and rules that only worked on the sample policy. I passed each report back to Codex to fix and add as regression tests, and repeated until the reviewer found no blocking issues. I also had it add a held-out set to measure what the rules weren't tuned on.

## 🏁 Where I stopped

Finished: the CLI works, every reviewer-reported failure has a regression test, and the held-out cases are scored. The two held-out misses and the limits above are left open on purpose.
