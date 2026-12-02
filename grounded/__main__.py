"""Command-line interface for the policy checker."""

import argparse
import json
from pathlib import Path

from . import check


def main():
    parser = argparse.ArgumentParser(description="Check an answer against a reference policy.")
    parser.add_argument("--ref", required=True, type=Path, help="UTF-8 policy file")
    answer_source = parser.add_mutually_exclusive_group(required=True)
    answer_source.add_argument("--answer", help="Answer text")
    answer_source.add_argument("--answer-file", type=Path, help="UTF-8 answer file")
    parser.add_argument("--require", action="append", help="Required phrase, repeatable")
    parser.add_argument("--json", action="store_true", help="Output the result as JSON")
    args = parser.parse_args()

    try:
        reference = args.ref.read_text(encoding="utf-8")
        answer = args.answer if args.answer_file is None else args.answer_file.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        parser.error(str(error))

    result = check(reference, answer, args.require)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for claim in result["claims"]:
            print(f"[{claim['verdict']:<12}] {claim['coverage']:.2f}  {claim['claim']}")
            if claim["evidence"]:
                print(f"               ↳ Evidence: {claim['evidence']}")
            print(f"               ↳ {claim['reason']}")
        missing = ", ".join(result["missing"]) or "none"
        print(f"Overall: {result['overall']}   Missing: {missing}")
    return 0 if result["overall"] == "SUPPORTED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
