"""Split the answer into claims and the reference into evidence sentences.
Normalize words and score each sentence by how much of the claim it covers.
Check relevant sentences for contradictions before selecting support.
Use the strongest evidence and break ties by reference order.
Keep the original wording available for evidence and explanations.
"""

import re

SUPPORT_MIN = 0.7
PARTIAL_MIN = 0.4
CONTRADICT_MIN = 0.5
CONTRADICT_SHARED_MIN = 3
SHORT_CONTRADICT_MIN = 2

STOPWORDS = set("""
a an and are as at be been but by can had has have i in is it its of or
our that the their them they this to was were will with would your you'll
""".split())
SENTENCE_BREAK = re.compile(
    r"(?<=[.!?])(?<!\be\.g\.)(?<!\bi\.e\.)(?<!\bu\.s\.)(?<![ap]\.m\.)[^\S\n]+|\n+",
    re.IGNORECASE,
)
INLINE_ABBREVIATION = re.compile(r"\b(?:e\.g\.|i\.e\.)", re.IGNORECASE)
COUNTRY_ABBREVIATION = re.compile(r"\bu\.s\.", re.IGNORECASE)
CLAUSE_BREAK = re.compile(r";\s*|,\s+and\s+|,?\s+but\s+", re.IGNORECASE)
CLOCK = r"\b(?:0?[1-9]|1[0-2])(?::[0-5]\d)?[ \t]*[ap]\.?m\b\.?"
CLOCK_TIME = re.compile(CLOCK, re.IGNORECASE)
WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)?")

GREETING = re.compile(
    r"^(?:hello|hi(?: there)?|hey(?: there)?|good news|good morning|good afternoon|good evening|"
    r"(?:thanks|thank you) for (?:reaching out|contacting us))"
    r"(?:[.!?]+$|,\s*|$)",
    re.IGNORECASE,
)
FREE_PRICE = re.compile(r"(?<![\w-])free(?![\w-])", re.IGNORECASE)
OFFER = re.compile(r"\bqualif(?:y|ies) for\s+", re.IGNORECASE)
SUBJECT = re.compile(r"\b(?:can(?:not)?|is|are|must|may|costs?)\s+", re.IGNORECASE)
REFUND_ACTION = re.compile(r"\b(?:return|refund)(?:ed)?\b", re.IGNORECASE)
NON_REFUNDABLE = re.compile(r"\bnon-refundable\b", re.IGNORECASE)


def clock_time(text):
    text = text.lower().replace(".", "")
    hour, _, minutes = text[:-2].strip().partition(":")
    hour_24 = int(hour) % 12 + 12 * text.endswith("pm")
    return f"{hour_24:02}:{minutes or '00'}"


def tokens(text):
    text = CLOCK_TIME.sub(lambda match: " clock" + clock_time(match[0]).replace(":", "") + " ", text)
    text = INLINE_ABBREVIATION.sub(" ", text)
    text = COUNTRY_ABBREVIATION.sub("US", text)
    words = WORD.findall(text.lower().replace("’", "'"))
    normalized = set()
    for word in words:
        if word in STOPWORDS:
            continue
        if len(word) >= 5 and word.endswith("ies"):
            word = word[:-3] + "y"
        else:
            for suffix in ("ing", "ed", "es", "s"):
                if len(word) - len(suffix) >= 3 and word.endswith(suffix):
                    if suffix == "s" and word.endswith(("ss", "us", "is")):
                        continue
                    if suffix == "es" and not word.endswith(("ches", "shes", "xes", "zes", "sses")):
                        continue
                    word = word[:-len(suffix)]
                    break
        normalized.add(word)
    return normalized


def split_claims(answer):
    claims = []
    for sentence in SENTENCE_BREAK.split(answer.strip()):
        sentence = GREETING.sub("", sentence.strip(), count=1).strip()
        start = 0
        for joiner in CLAUSE_BREAK.finditer(sentence):
            left = sentence[start:joiner.start()].strip()
            right = sentence[joiner.end():]
            next_joiner = CLAUSE_BREAK.search(right)
            next_clause = right[:next_joiner.start()] if next_joiner else right
            if len(tokens(left)) >= 3 and len(tokens(next_clause)) >= 3:
                claims.append(left)
                start = joiner.end()
        if remainder := sentence[start:].strip():
            claims.append(remainder)
    return claims


def split_reference(reference):
    sentences = []
    for line in reference.splitlines():
        line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", line).strip()
        sentences.extend(sentence for sentence in SENTENCE_BREAK.split(line) if sentence)
    return sentences


def coverage(claim_tokens, evidence_tokens):
    return len(claim_tokens & evidence_tokens) / len(claim_tokens) if claim_tokens else 0.0


def best_evidence(claim_tokens, reference_sentences):
    candidates = (
        (sentence, coverage(claim_tokens, sentence_tokens))
        for sentence, sentence_tokens in reference_sentences
    )
    return max(candidates, key=lambda candidate: candidate[1], default=("", 0.0))


NUMBER_WORDS = {
    word: str(value)
    for value, word in enumerate(
        "one two three four five six seven eight nine ten eleven twelve".split(), 1
    )
}
NUMBER_WORD = re.compile(r"\b(?:" + "|".join(NUMBER_WORDS) + r")\b")
AMOUNT = r"\d+(?:,\d{3})*(?:\.\d+)?"
QUANTITY = rf"{AMOUNT}(?:\s*[-–]\s*{AMOUNT})?"
FACT = re.compile(
    rf"(?P<money>\$\s*{QUANTITY}(?!\w)|\b{QUANTITY}\s+dollars?\b)"
    rf"|(?P<percentage>\b{QUANTITY}\s*(?:%|percent\b))"
    rf"|(?P<duration>\b{QUANTITY}\s+(?:business\s+)?(?:minutes?|hours?|days?|weeks?|months?|years?)\b)"
    rf"|(?P<time>{CLOCK})"
    rf"|(?P<number>\b{QUANTITY}\b)"
)
NEGATION = re.compile(
    r"\b(?:not|no|never|cannot|can't|won't|isn't|aren't|don't|doesn't|final\s+sale)\b|\bnon-"
)


def normalize_numbers(text):
    return NUMBER_WORD.sub(lambda match: NUMBER_WORDS[match[0]], text.lower())


def vocabulary(text):
    # Quantities are checked as facts, including equivalent spellings.
    text = re.sub(r"\bgo back to\b", "return to", text.lower())
    words = tokens(FACT.sub(" ", normalize_numbers(text))) - {"you", "we", "us"}
    if "need" in words:
        words.remove("need")
        words.update(tokens("required"))
    return words


def extract_facts(text):
    text = normalize_numbers(text)
    facts = {}
    for match in FACT.finditer(text):
        kind = match.lastgroup
        value = re.sub(r"\s*[-–]\s*", "-", " ".join(match[0].split())).replace(",", "")
        if kind == "money":
            value = "$" + re.sub(r"\$|\s+dollars?$", "", value).strip()
        if kind == "percentage":
            value = re.sub(r"\s*(?:percent|%)$", "%", value)
        if kind == "time":
            value = clock_time(value)
        if kind == "duration":
            amount, unit = value.split(" ", 1)
            value = f"{amount} {unit.rstrip('s')}s"
        facts.setdefault(kind, set()).add(value)
    return facts


def has_negation(text):
    return bool(NEGATION.search(text.lower().replace("’", "'")))


def missing_facts(claim_facts, evidence_facts):
    return [
        (kind, value)
        for kind in sorted(claim_facts)
        for value in sorted(claim_facts[kind] - evidence_facts.get(kind, set()))
    ]


def price_statement(text):
    head, offer = "", text
    if match := OFFER.search(text):
        head, offer = text[:match.start()], text[match.end():]
    if (free := FREE_PRICE.search(offer)) and not has_negation(offer[:free.start()]):
        item, _, condition = FREE_PRICE.sub("", offer, count=1).partition(" for ")
        return tokens(item), {"$0"}, tokens(head or condition)
    price = re.search(r"\bcosts?\s+|\bis\s+(?=\$)|\bare\s+(?=\$)", offer, re.IGNORECASE)
    if not price:
        return set(), set(), set()
    amount, _, condition = offer[price.end():].partition(" for ")
    return tokens(offer[:price.start()]), extract_facts(amount).get("money", set()), tokens(condition)


def price_conflict(claim, evidence):
    subject, prices, condition = price_statement(claim)
    other_subject, other_prices, other_condition = price_statement(evidence)
    matching_scope = not (condition and other_condition) or condition == other_condition
    if subject and subject == other_subject and matching_scope and prices and other_prices:
        if prices.isdisjoint(other_prices):
            return 1.0, (
                f"The claim gives a price of {' or '.join(sorted(prices))}, "
                f"while the policy gives {' or '.join(sorted(other_prices))}."
            )
    return None


def fact_conflict(claim, claim_facts, evidence):
    claim_context = vocabulary(claim) - {"within", "from"}
    evidence_context = vocabulary(evidence) - {"within", "from"}
    if not (claim_context <= evidence_context or evidence_context <= claim_context):
        return None

    evidence_facts = extract_facts(evidence)
    for kind, value in missing_facts(claim_facts, evidence_facts):
        if kind in evidence_facts:
            alternatives = " or ".join(sorted(evidence_facts[kind]))
            return f"The claim says {value}, while the policy gives {alternatives}."
    return None


def eligibility_conflict(claim, evidence, claim_tokens, evidence_tokens, strong_match, claim_facts):
    if has_negation(claim) == has_negation(evidence):
        return None

    # Check the eligibility statement independently of the attached time window.
    core = re.split(r"\s+within\s+", claim, maxsplit=1, flags=re.IGNORECASE)[0]
    core_tokens = tokens(NEGATION.sub("", core))
    restriction = evidence_tokens
    # A refund restriction can conflict with a return offer for the same subject.
    if (action := REFUND_ACTION.search(core)) and NON_REFUNDABLE.search(evidence):
        restriction = tokens(NON_REFUNDABLE.sub(action[0], evidence))
    core_score = coverage(core_tokens, restriction)
    subjects = [SUBJECT.split(text, maxsplit=1) for text in (core, evidence)]
    same_subject = all(len(parts) == 2 for parts in subjects) and (
        tokens(subjects[0][0]) == tokens(subjects[1][0])
    )
    condition = re.split(r"\b(?:once|unless|if|before|after|within)\b", evidence, maxsplit=1, flags=re.IGNORECASE)
    if len(condition) == 2 and not tokens(condition[1]) <= claim_tokens:
        return None
    if same_subject and core_score == 1 and len(core_tokens) >= SHORT_CONTRADICT_MIN:
        return core_score, "The policy states the opposite for the same subject."
    if strong_match and (
        evidence_tokens - claim_tokens <= tokens("not no cannot never non final")
        or (core == claim and same_subject and not claim_facts)
    ):
        return coverage(claim_tokens, evidence_tokens), "Only one of the claim and the evidence contains a negation cue."
    return None


def contradiction(claim, claim_tokens, claim_facts, evidence, evidence_tokens):
    if conflict := price_conflict(claim, evidence):
        return conflict

    score = coverage(claim_tokens, evidence_tokens)
    strong_match = score >= CONTRADICT_MIN and len(claim_tokens & evidence_tokens) >= CONTRADICT_SHARED_MIN
    if strong_match and (reason := fact_conflict(claim, claim_facts, evidence)):
        return score, reason

    return eligibility_conflict(claim, evidence, claim_tokens, evidence_tokens, strong_match, claim_facts)


def judge_claim(claim, reference_sentences, policy_vocabulary):
    claim_tokens = tokens(claim)
    evidence, score = best_evidence(claim_tokens, reference_sentences)
    claim_facts = extract_facts(claim)
    conflicts = [
        (match[0], sentence, match[1])
        for sentence, words in reference_sentences
        if (match := contradiction(claim, claim_tokens, claim_facts, sentence, words))
    ]
    absent_facts = missing_facts(claim_facts, extract_facts(evidence))
    negation_differs = has_negation(claim) != has_negation(evidence)
    missing_words = ", ".join(sorted(claim_tokens - tokens(evidence)))
    novel_words = ", ".join(sorted(vocabulary(claim) - policy_vocabulary))

    if conflicts:
        score, evidence, reason = max(conflicts, key=lambda match: match[0])
        verdict = "CONTRADICTED"
    elif score >= PARTIAL_MIN and novel_words:
        verdict = "PARTIAL"
        reason = f"The claim adds terms absent from the policy: {novel_words}."
    elif score >= SUPPORT_MIN and not absent_facts and not negation_differs:
        verdict = "SUPPORTED"
        reason = "The evidence covers most claim terms and includes every extracted fact."
    elif score >= PARTIAL_MIN:
        verdict = "PARTIAL"
        if absent_facts:
            values = ", ".join(value for _, value in absent_facts)
            reason = f"The best evidence lacks these claim facts: {values}."
        elif negation_differs:
            reason = "The evidence differs in negation, with too little overlap to call it a contradiction."
        else:
            reason = f"The best evidence misses these claim terms: {missing_words}."
    else:
        verdict = "UNSUPPORTED"
        reason = (
            f"The best evidence misses these claim terms: {missing_words}."
            if missing_words and evidence else "There is too little text to match the claim to evidence."
        )

    return {
        "claim": claim,
        "verdict": verdict,
        "coverage": round(score, 2),
        "evidence": evidence,
        "reason": reason,
    }


def find_missing(answer, required_facts):
    answer_tokens = tokens(answer)
    return [phrase for phrase in required_facts if not tokens(phrase) <= answer_tokens]


def check(reference: str, answer: str, required_facts: list[str] | None = None) -> dict:
    """Report claim verdicts and required phrases missing from the answer."""
    sentences = [(sentence, tokens(sentence)) for sentence in split_reference(reference)]
    policy_vocabulary = vocabulary(reference)
    claims = [judge_claim(claim, sentences, policy_vocabulary) for claim in split_claims(answer)]
    verdicts = {claim["verdict"] for claim in claims}
    if "CONTRADICTED" in verdicts:
        overall = "CONTRADICTED"
    elif verdicts == {"SUPPORTED"}:
        overall = "SUPPORTED"
    elif "SUPPORTED" in verdicts:
        overall = "MIXED"
    elif "PARTIAL" in verdicts:
        overall = "PARTIAL"
    else:
        overall = "UNSUPPORTED"
    return {"overall": overall, "claims": claims, "missing": find_missing(answer, required_facts or [])}
