"""Load the policy documents into redacted passages (docs/tickets/week2-01-policy-passages.md).

Rules this module enforces (CLAUDE.md):

* The named insured and the property or garaging address are removed while a passage is
  made, so nothing built from a passage (a cache, a model call, a log) can hold them.
  A document whose name or address can't be read is refused: we can't mask what we
  can't find.
* Policy number, dates and document ID come from the document, never the file name.
* A document that can't be read with certainty is refused, not loaded with a guess.
* Logs and refusals carry file names, counts and fixed reasons, never document text.

Passages still hold the limits and deductibles printed in the document. They are not a
source of coverage figures: those come only from ``app.legacy.coverage``.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from functools import cache
from pathlib import Path

from app.config import FIXTURES_DIR
from app.modernization.claim_summary import redact

logger = logging.getLogger("app.policy_documents")

POLICY_DOCUMENTS_DIR = FIXTURES_DIR / "policy_documents"
FILE_PATTERN = "JVM-DOC-*.md"

BASE = "base"
RENEWAL = "renewal"
AMENDMENT = "amendment"
DOCUMENT_KINDS = {
    "declarations and policy wording": BASE,
    "renewal declarations and policy wording": RENEWAL,
    "amended declarations and policy wording": AMENDMENT,
}
POLICY_TYPES = {"HO": "Homeowners", "PA": "Personal auto"}

HEADING_RE = re.compile(r"^#{2,3}\s+(?P<title>.+?)\s*$")
HEADER_FIELD_RE = re.compile(r"^-\s+\*\*(?P<label>[^*]+?):\*\*\s*(?P<value>.*?)\s*$")
TABLE_ROW_RE = re.compile(r"^\s*\|\s*(?P<label>[^|]+?)\s*\|\s*(?P<value>.*?)\s*\|\s*$")
# Sections that list separate rules: each bullet or table row becomes its own passage, so
# "a detached garage" isn't blurred by the other coverages beside it.
SPLIT_SECTION_RE = re.compile(r"\b(?:coverages?|deductibles?|conditions)\b", re.IGNORECASE)
BULLET_RE = re.compile(r"^[-*]\s+(?P<text>.+)$")
BULLET_NAME_RE = re.compile(r"^(?:\*\*(?P<bold>[^*]+?):?\*\*|(?P<plain>[^:]{1,60}):)")
TABLE_RULE_RE = re.compile(r"^\s*\|[\s|:-]+\|\s*$")
NAME_LABEL_RE = re.compile(r"\bnamed insured\b", re.IGNORECASE)
ADDRESS_LABEL_RE = re.compile(r"\b(?:residence premises|address)\b", re.IGNORECASE)

DOCUMENT_ID_RE = re.compile(r"JVM-DOC-[A-Z]{2}-\d+-\d{4}(?:-A\d+)?")
POLICY_NUMBER_RE = re.compile(r"JVM-(?P<type>[A-Z]{2})-\d+")
_DATE = r"\d{2}/\d{2}/\d{4}"
TERM_RE = re.compile(rf"(?P<start>{_DATE}) to (?P<end>{_DATE})(?!\d)")
EFFECTIVE_RE = re.compile(rf"\beffective ({_DATE})(?!\d)", re.IGNORECASE)
FORM_RE = re.compile(r"(?P<form>JV-[A-Z]{2} \d+ \(\d{2}/\d{2}\))")


class PolicyDocumentError(ValueError):
    """A document that was refused. Names the file and the reason, never its contents."""

    def __init__(self, file_name: str, reason: str) -> None:
        super().__init__(f"{file_name}: {reason}")
        self.file_name = file_name
        self.reason = reason


@dataclass(frozen=True, slots=True)
class Passage:
    """One section, or one bullet or row of it, already redacted.

    ``text`` starts with the label line. ``item`` names the bullet or row, and is empty
    when the passage is the whole section.
    """

    passage_id: str
    document_id: str
    policy_number: str
    section: str
    text: str
    item: str = ""

    @property
    def title(self) -> str:
        return f"{self.section}: {self.item}" if self.item else self.section


@dataclass(frozen=True, slots=True)
class PolicyDocument:
    document_id: str
    policy_number: str
    policy_type: str
    kind: str
    term_start: date
    term_end: date
    effective_date: date
    issued_date: date
    replaces: str | None
    form_edition: str
    passages: tuple[Passage, ...]


@dataclass(frozen=True, slots=True)
class LoadResult:
    documents: tuple[PolicyDocument, ...]
    refusals: tuple[PolicyDocumentError, ...]


def load_policy_documents(root: Path = POLICY_DOCUMENTS_DIR) -> LoadResult:
    """Read every policy document in ``root`` and its ``corpus`` folder.

    A refused document is reported and left out; the others still load.
    """
    documents: dict[str, PolicyDocument] = {}
    refusals: list[PolicyDocumentError] = []
    for path in [*sorted(root.glob(FILE_PATTERN)), *sorted(root.glob(f"corpus/{FILE_PATTERN}"))]:
        try:
            document = load_policy_document(path)
            if document.document_id in documents:
                raise PolicyDocumentError(path.name, "its document ID was already loaded")
        except PolicyDocumentError as error:
            logger.warning("policy_document refused file=%s reason=%s", path.name, error.reason)
            refusals.append(error)
        else:
            documents[document.document_id] = document
    logger.info(
        "policy_documents loaded=%d refused=%d passages=%d",
        len(documents),
        len(refusals),
        sum(len(document.passages) for document in documents.values()),
    )
    return LoadResult(tuple(documents.values()), tuple(refusals))


@cache
def policy_documents() -> tuple[PolicyDocument, ...]:
    """The documents on file, read once per run. Refused ones are logged and left out."""
    return load_policy_documents().documents


def load_policy_document(path: Path) -> PolicyDocument:
    """Read one document, or raise ``PolicyDocumentError`` naming the file."""
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        # "from None": the original error carries the document's bytes.
        raise PolicyDocumentError(path.name, "the file is not UTF-8 text") from None
    return _parse(text, path.name)


def _parse(text: str, file_name: str) -> PolicyDocument:
    def refuse(reason: str) -> PolicyDocumentError:
        return PolicyDocumentError(file_name, reason)

    lines = text.splitlines()
    first_heading = next((i for i, line in enumerate(lines) if HEADING_RE.match(line)), len(lines))
    header = _fields(lines[:first_heading], HEADER_FIELD_RE)
    body = lines[first_heading:]
    declarations = _fields(_section_lines(body, "declarations"), TABLE_ROW_RE)

    def one(fields: dict[str, list[str]], label: str) -> str:
        values = [value for value in fields.get(label, []) if value]
        if not values:
            raise refuse(f"{label} is missing")
        if len(values) > 1:
            raise refuse(f"{label} appears more than once")
        return values[0]

    def read_date(value: str, label: str) -> date:
        try:
            return datetime.strptime(value, "%m/%d/%Y").date()
        except ValueError:
            raise refuse(f"{label} is not a readable date") from None

    document_id = one(header, "document")
    if not DOCUMENT_ID_RE.fullmatch(document_id):
        raise refuse("document is not a document ID")
    kind = DOCUMENT_KINDS.get(one(header, "document type").lower())
    if kind is None:
        raise refuse("document type is not one we know")
    issued_date = read_date(one(header, "declarations issued"), "declarations issued")

    policy_number = one(declarations, "policy number")
    number_match = POLICY_NUMBER_RE.fullmatch(policy_number)
    if number_match is None or number_match["type"] not in POLICY_TYPES:
        raise refuse("policy number is not a homeowners or auto policy number")
    term = TERM_RE.match(one(declarations, "policy period"))
    if term is None:
        raise refuse("policy period is not two readable dates")
    term_start = read_date(term["start"], "policy period start")
    term_end = read_date(term["end"], "policy period end")
    if term_end < term_start:
        raise refuse("policy period ends before it starts")
    form = FORM_RE.match(one(declarations, "policy form"))
    if form is None:
        raise refuse("policy form has no readable edition")

    replaces = None
    effective_date = term_start
    if kind == AMENDMENT:
        replaces = one(header, "replaces")
        if not DOCUMENT_ID_RE.fullmatch(replaces) or replaces == document_id:
            raise refuse("replaces does not name another document")
        stated = EFFECTIVE_RE.findall(one(header, "reason for this version"))
        if len(stated) != 1:
            raise refuse("reason for this version does not give one effective date")
        effective_date = read_date(stated[0], "effective date")
    elif "replaces" in header:
        raise refuse("replaces is given, but the document type is not an amendment")

    kept, names, addresses = _take_personal_rows(body)
    if not names:
        raise refuse("named insured is missing, so it can't be masked")
    if not addresses:
        raise refuse("residence premises or garaging address is missing, so it can't be masked")

    policy_type = POLICY_TYPES[number_match["type"]]
    passages: list[Passage] = []
    used: dict[str, int] = {}
    for title, section_text in _sections(kept):
        section = _mask(title, names, addresses)
        label = f"{document_id} | {policy_type} | {section}"
        for item, text in _items(section, _mask(section_text, names, addresses)):
            slug = re.sub(r"[^a-z0-9]+", "-", f"{section} {item}".lower()).strip("-")
            used[slug] = used.get(slug, 0) + 1
            if used[slug] > 1:
                slug = f"{slug}-{used[slug]}"
            passages.append(
                Passage(
                    passage_id=f"{document_id}#{slug}",
                    document_id=document_id,
                    policy_number=policy_number,
                    section=section,
                    text=f"{label}\n{text}",
                    item=item,
                )
            )
    return PolicyDocument(
        document_id=document_id,
        policy_number=policy_number,
        policy_type=policy_type,
        kind=kind,
        term_start=term_start,
        term_end=term_end,
        effective_date=effective_date,
        issued_date=issued_date,
        replaces=replaces,
        form_edition=form["form"],
        passages=tuple(passages),
    )


def _fields(lines: Iterable[str], pattern: re.Pattern[str]) -> dict[str, list[str]]:
    fields: dict[str, list[str]] = {}
    for line in lines:
        if match := pattern.match(line):
            fields.setdefault(match["label"].lower(), []).append(match["value"])
    return fields


def _section_lines(body: list[str], title: str) -> list[str]:
    """The lines under one heading, up to the next ``##`` or ``###`` heading."""
    inside = False
    found: list[str] = []
    for line in body:
        if heading := HEADING_RE.match(line):
            inside = heading["title"].lower() == title
        elif inside:
            found.append(line)
    return found


def _take_personal_rows(body: list[str]) -> tuple[list[str], list[str], list[str]]:
    """Drop every name and address row, and return their values so they can be masked."""
    kept: list[str] = []
    names: list[str] = []
    addresses: list[str] = []
    for line in body:
        row = TABLE_ROW_RE.match(line)
        if row and NAME_LABEL_RE.search(row["label"]):
            names.append(row["value"])
        elif row and ADDRESS_LABEL_RE.search(row["label"]):
            addresses.append(row["value"])
        else:
            kept.append(line)
    return kept, [name for name in names if name], [address for address in addresses if address]


def _mask(text: str, names: list[str], addresses: list[str]) -> str:
    for address in addresses:
        text = redact(text, {"property_address": address})
    for name in names:
        text = redact(text, {"holder_name": name})
    return text


def _sections(body: list[str]) -> list[tuple[str, str]]:
    """Split at ``##`` and ``###``. A heading with no text of its own joins the next section.

    The joined passage is named after the heading its text sits under and keeps both
    heading lines.
    """
    sections: list[tuple[str, str]] = []
    title = ""
    block: list[str] = []
    has_text = False
    for line in body:
        if heading := HEADING_RE.match(line):
            if has_text:
                sections.append((title, "\n".join(block).strip()))
                block, has_text = [], False
            title = heading["title"]
        elif line.strip():
            has_text = True
        block.append(line)
    if has_text:
        sections.append((title, "\n".join(block).strip()))
    return sections


def _items(section: str, text: str) -> list[tuple[str, str]]:
    """One (name, text) per bullet or table row of a section that lists separate rules.

    Whatever comes before the first one (headings, an introduction, the table's header) is
    repeated on each, and a line after one stays with it, so no text is lost.
    """
    if not SPLIT_SECTION_RE.search(section):
        return [("", text)]
    lead: list[str] = []
    items: list[tuple[str, list[str]]] = []
    lines = text.splitlines()
    for index, line in enumerate(lines):
        row = TABLE_ROW_RE.match(line)
        header = index + 1 < len(lines) and TABLE_RULE_RE.match(lines[index + 1])
        if bullet := BULLET_RE.match(line):
            name = BULLET_NAME_RE.match(bullet["text"])
            items.append(((name["bold"] or name["plain"]).strip() if name else "", [line]))
        elif row and not header and not TABLE_RULE_RE.match(line):
            items.append((row["label"], [line]))
        elif items:
            items[-1][1].append(line)
        else:
            lead.append(line)
    if not items:
        return [("", text)]
    return [(name, "\n".join([*lead, *body]).strip()) for name, body in items]
