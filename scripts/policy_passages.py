"""Print how many passages each policy document and each section gives.

Usage:
    uv run python -m scripts.policy_passages

Coverage, deductible and condition sections give one passage per bullet or row.
Prints document IDs, section headings and counts only, never policy text. Exits 1 if
any document was refused, naming the file and the reason.
"""

from __future__ import annotations

import sys
from collections import Counter

from app.modernization.policy_documents import load_policy_documents


def main() -> None:
    result = load_policy_documents()
    print("Passages per document")
    for document in result.documents:
        print(f"  {len(document.passages):>5}  {document.document_id}")
    sections = Counter(
        passage.section for document in result.documents for passage in document.passages
    )
    print("Passages per section")
    for section, count in sorted(sections.items(), key=lambda item: (-item[1], item[0])):
        print(f"  {count:>5}  {section}")
    print(
        f"Total: {len(result.documents)} documents, {sections.total()} passages, "
        f"{len(result.refusals)} refused"
    )
    for refusal in result.refusals:
        print(f"refused: {refusal}", file=sys.stderr)
    if result.refusals:
        sys.exit(1)


if __name__ == "__main__":
    main()
