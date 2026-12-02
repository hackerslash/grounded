"""Split the answer into claims and the reference into evidence sentences.
Normalize words and score each sentence by how much of the claim it covers.
Use the strongest sentence for each claim, breaking ties by reference order.
Keep the original wording available for evidence and explanations.
"""

import re

SUPPORT_MIN = 0.7
PARTIAL_MIN = 0.4
CONTRADICT_MIN = 0.5

STOPWORDS = set("""
a an and are as at be been but by can had has have i in is it its of or
our that the their them they this to was were will with would your you'll
""".split())
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+|\n+")
CLAUSE_BREAK = re.compile(r";\s*|,\s+and\s+|,?\s+but\s+", re.IGNORECASE)
WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)?")

def tokens(text):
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
