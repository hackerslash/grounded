"""Split the answer into claims and the reference into evidence sentences.
Normalize words and score each sentence by how much of the claim it covers.
Use the strongest sentence for each claim, breaking ties by reference order.
Compare extracted facts and negation before applying coverage thresholds.
Keep the original wording available for evidence and explanations.
"""

import re

SUPPORT_MIN = 0.7
PARTIAL_MIN = 0.4
CONTRADICT_MIN = 0.5
CONTRADICT_SHARED_MIN = 3

STOPWORDS = set("""
a an and are as at be been but by can had has have i in is it its of or
our that the their them they this to was were will with would your you'll
""".split())
SENTENCE_BREAK = re.compile(
    r"(?<=[.!?])(?<!\be\.g\.)(?<!\bi\.e\.)(?<!\bu\.s\.)[^\S\n]+|\n+",
    re.IGNORECASE,
)
INLINE_ABBREVIATION = re.compile(r"\b(?:e\.g\.|i\.e\.)", re.IGNORECASE)
COUNTRY_ABBREVIATION = re.compile(r"\bu\.s\.", re.IGNORECASE)
CLAUSE_BREAK = re.compile(r";\s*|,\s+and\s+|,?\s+but\s+", re.IGNORECASE)
WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)?")

GREETING = re.compile(
    r"^(?:hello|hi|hey|good morning|good afternoon|good evening|"
    r"(?:thanks|thank you) for (?:reaching out|contacting us))"
    r"(?:[.!?]+$|,\s*|$)",
    re.IGNORECASE,
)
FREE_SHIPPING = re.compile(
    r"\b(?:(?P<service>standard|express) shipping is free"
    r"|free (?P<offer>standard|express) shipping)\b",
    re.IGNORECASE,
)


def normalize_shipping_price(text, price):
    return FREE_SHIPPING.sub(
        lambda match: f"{match['service'] or match['offer']} shipping costs {price}",
        text,
    )


def tokens(text):
    text = normalize_shipping_price(text, "")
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
    text = normalize_numbers(normalize_shipping_price(text, "$0"))
    facts = {}
    for match in FACT.finditer(text):
        kind = match.lastgroup
        value = re.sub(r"\s*[-–]\s*", "-", " ".join(match[0].split())).replace(",", "")
        if kind == "money":
            value = "$" + re.sub(r"\$|\s+dollars?$", "", value).strip()
        if kind == "percentage":
            value = re.sub(r"\s*(?:percent|%)$", "%", value)
        if kind == "duration":
            amount, unit = value.split(" ", 1)
            value = f"{amount} {unit.rstrip('s')}s"
        facts.setdefault(kind, set()).add(value)
    return facts


def has_negation(text):
    return bool(NEGATION.search(text.lower().replace("’", "'")))


def judge_claim(claim, reference_sentences, policy_vocabulary):
    claim_tokens = tokens(claim)
    evidence, score = best_evidence(claim_tokens, reference_sentences)
    claim_facts = extract_facts(claim)
    evidence_facts = extract_facts(evidence)
    missing_facts = [
        (kind, value)
        for kind in sorted(claim_facts)
        for value in sorted(claim_facts[kind] - evidence_facts.get(kind, set()))
    ]
    conflict = next(
        ((value, sorted(evidence_facts[kind])) for kind, value in missing_facts if kind in evidence_facts),
        None,
    )
    negation_differs = has_negation(claim) != has_negation(evidence)
    evidence_tokens = tokens(evidence)
    can_contradict = (
        score >= CONTRADICT_MIN
        and len(claim_tokens & evidence_tokens) >= CONTRADICT_SHARED_MIN
    )
    missing_words = ", ".join(sorted(claim_tokens - evidence_tokens))
    novel_words = ", ".join(sorted(vocabulary(claim) - policy_vocabulary))

    if can_contradict and conflict:
        value, alternatives = conflict
        verdict = "CONTRADICTED"
        reason = f"The claim says {value}, while the policy gives {' or '.join(alternatives)}."
    elif can_contradict and negation_differs:
        verdict = "CONTRADICTED"
        reason = "Only one of the claim and the evidence contains a negation cue."
    elif score >= PARTIAL_MIN and novel_words:
        verdict = "PARTIAL"
        reason = f"The claim adds terms absent from the policy: {novel_words}."
    elif score >= SUPPORT_MIN and not missing_facts and not negation_differs:
        verdict = "SUPPORTED"
        reason = "The evidence covers most claim terms and includes every extracted fact."
    elif score >= PARTIAL_MIN:
        verdict = "PARTIAL"
        if missing_facts:
            values = ", ".join(value for _, value in missing_facts)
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
