"""Policy documents become redacted passages (docs/tickets/week2-01-policy-passages.md)."""

import logging
import re
from datetime import date

import pytest

from app.modernization.policy_documents import (
    POLICY_DOCUMENTS_DIR,
    PolicyDocumentError,
    load_policy_document,
    load_policy_documents,
)
from scripts import policy_passages

SAMPLE = """\
# Juniper Vale Mutual · Homeowners policy JVM-HO-99001

- **Document:** JVM-DOC-HO-99001-2026
- **Document type:** Declarations and policy wording
- **Declarations issued:** 12/01/2025

## Declarations

| Item | Detail |
| --- | --- |
| Policy number | JVM-HO-99001 |
| Named insured | Robin Vantreese |
| Residence premises | 7 Sample Orchard Lane, Testford, OR |
| Policy period | 01/01/2026 to 12/31/2026, 12:01 a.m. standard time |
| Policy form | JV-HO 3 (01/24) Homeowners Special Form |

## Policy wording

### Agreement

Robin Vantreese agrees. A tree at 7 Sample Orchard Lane is covered. Ms. Vantreese, see AS400-771203.
Notices go to 7 Sample Orchard Lane, Testford, OR. ROBIN signed.

### Section I: Conditions

Tell us within 60 days.
"""
AMENDMENT = SAMPLE.replace(
    "- **Document:** JVM-DOC-HO-99001-2026", "- **Document:** JVM-DOC-HO-99001-2026-A1"
).replace(
    "- **Document type:** Declarations and policy wording\n",
    "- **Document type:** Amended declarations and policy wording\n"
    "- **Replaces:** JVM-DOC-HO-99001-2026\n"
    "- **Reason for this version:** Deductible changed, effective 03/04/2026.\n",
)


@pytest.fixture(scope="module")
def loaded():
    return load_policy_documents()


@pytest.fixture(scope="module")
def by_id(loaded):
    return {document.document_id: document for document in loaded.documents}


def write(folder, text, name="JVM-DOC-HO-99001-2026.md"):
    path = folder / name
    path.write_text(text, encoding="utf-8")
    return path


def personal_details():
    """Names and addresses read straight from the files, independently of the loader."""
    details = {}
    for path in POLICY_DOCUMENTS_DIR.rglob("JVM-DOC-*.md"):
        text = path.read_text(encoding="utf-8")
        name = re.search(r"^\| Named insured \| (.+?) \|$", text, re.MULTILINE)[1]
        address = re.search(
            r"^\| (?:Residence premises|Garaging address) \| (.+?) \|$", text, re.MULTILINE
        )[1]
        details[path.stem] = (name, address)
    return details


def test_all_215_documents_load(loaded):
    assert len(loaded.documents) == 215
    assert loaded.refusals == ()
    assert len({d.policy_number for d in loaded.documents}) == 182


def test_amendment_and_base_dates(by_id):
    amendment = by_id["JVM-DOC-HO-20481-2026-A1"]
    assert amendment.effective_date == date(2026, 10, 28)
    assert amendment.replaces == "JVM-DOC-HO-20481-2026"
    assert amendment.kind == "amendment"

    base = by_id["JVM-DOC-HO-20481-2026"]
    assert base.effective_date == base.term_start == date(2026, 1, 1)
    assert base.term_end == date(2026, 12, 31)
    assert base.issued_date == date(2025, 12, 2)
    assert base.replaces is None
    assert base.form_edition == "JV-HO 3 (01/24)"


def test_renewal_and_older_form_edition(by_id):
    assert by_id["JVM-DOC-HO-30682-2023"].form_edition == "JV-HO 3 (07/19)"
    renewal = by_id["JVM-DOC-HO-30682-2024"]
    assert renewal.kind == "renewal"
    assert renewal.effective_date == renewal.term_start


def test_passages_split_at_headings_and_start_with_the_label(loaded, by_id):
    for document in loaded.documents:
        for passage in document.passages:
            label = f"{document.document_id} | {document.policy_type} | {passage.section}"
            lines = passage.text.splitlines()
            assert lines[0] == label
            assert passage.policy_number == document.policy_number
            # No passage is only headings.
            assert any(line.strip() and not line.startswith("#") for line in lines[1:])

    passages = by_id["JVM-DOC-HO-17254-2024"].passages
    sections = list(dict.fromkeys(p.section for p in passages))
    assert sections == [
        "Declarations",
        "Coverages and limits",
        "Deductibles",
        "Forms and endorsements",
        "Agreement",
        "Section I: Property coverages",
        "Section I: Perils insured against",
        "Section I: Exclusions",
        "Section I: Conditions",
        "Section II: Liability coverages",
        "Oregon amendatory endorsement",
    ]
    assert by_id["JVM-DOC-PA-18732-2026"].policy_type == "Personal auto"


def test_heading_only_section_joins_the_next_one(tmp_path):
    document = load_policy_document(write(tmp_path, SAMPLE))
    assert [p.section for p in document.passages] == [
        "Declarations",
        "Agreement",
        "Section I: Conditions",
    ]
    assert document.passages[1].text.startswith(
        "JVM-DOC-HO-99001-2026 | Homeowners | Agreement\n## Policy wording\n\n### Agreement\n"
    )


def test_passage_ids_are_unique_and_stable(loaded, by_id, tmp_path):
    ids = [p.passage_id for d in loaded.documents for p in d.passages]
    assert len(ids) == len(set(ids))
    assert "JVM-DOC-HO-20481-2026#section-i-conditions-loss-settlement" in ids

    repeated = SAMPLE + "\n### Section I: Conditions\n\nA second part.\n"
    passages = load_policy_document(write(tmp_path, repeated)).passages
    assert [p.passage_id.split("#")[1] for p in passages[-2:]] == [
        "section-i-conditions",
        "section-i-conditions-2",
    ]


def test_no_passage_holds_a_name_part_or_address(by_id):
    details = personal_details()
    assert len(details) == 215
    for document_id, (name, address) in details.items():
        held = repr(by_id[document_id]).lower()  # passages and every other stored field
        assert address.lower() not in held, document_id
        assert address.split(",")[0].lower() not in held, document_id
        for part in name.lower().split():
            assert not re.search(rf"(?<!\w){re.escape(part)}(?!\w)", held), document_id


def test_surname_containing_tree_is_removed_and_the_word_tree_is_kept(by_id):
    surname = "Vantreese"
    affected = [
        document_id
        for document_id, (name, _) in personal_details().items()
        if surname in name and "-HO-" in document_id
    ]
    assert affected
    for document_id in affected:
        text = "\n".join(p.text for p in by_id[document_id].passages)
        assert surname.lower() not in text.lower()
        assert "a tree, limb or branch thrown by wind" in text


def test_names_addresses_and_case_references_in_the_wording_are_masked(tmp_path):
    text = load_policy_document(write(tmp_path, SAMPLE)).passages[1].text
    assert text.endswith(
        "[policyholder] agrees. A tree at [address] is covered. "
        "Ms. [policyholder], see [case reference removed].\n"
        "Notices go to [address]. [policyholder] signed."
    )


def test_name_and_address_rows_are_removed_not_just_masked(tmp_path):
    declarations = load_policy_document(write(tmp_path, SAMPLE)).passages[0].text
    assert "Named insured" not in declarations
    assert "Residence premises" not in declarations
    assert "| Policy number | JVM-HO-99001 |" in declarations


def test_a_second_insured_and_a_mailing_address_are_removed_too(tmp_path):
    extra = SAMPLE.replace(
        "| Policy period |",
        "| Additional named insured | Casey Marlowe |\n"
        "| Mailing address | 12 Other Street, Testford, OR |\n| Policy period |",
    ).replace("Tell us within 60 days.", "Marlowe, of 12 Other Street, tells us within 60 days.")
    held = repr(load_policy_document(write(tmp_path, extra)))
    assert "Marlowe" not in held
    assert "12 Other Street" not in held


def test_declarations_win_over_the_file_name(tmp_path):
    path = write(tmp_path, SAMPLE, name="JVM-DOC-PA-11111-2020.md")
    document = load_policy_document(path)
    assert document.policy_number == "JVM-HO-99001"
    assert document.document_id == "JVM-DOC-HO-99001-2026"
    assert document.term_start == date(2026, 1, 1)


@pytest.mark.parametrize(
    ("source", "old", "new", "reason"),
    [
        (SAMPLE, "| Policy number | JVM-HO-99001 |\n", "", "policy number is missing"),
        (SAMPLE, "| JVM-HO-99001 |", "| pending |", "policy number is not"),
        (SAMPLE, "- **Document:** JVM-DOC-HO-99001-2026\n", "", "document is missing"),
        (SAMPLE, "issued:** 12/01/2025", "issued:** 13/01/2025", "declarations issued is not"),
        (SAMPLE, "01/01/2026 to", "02/30/2026 to", "policy period start is not"),
        (SAMPLE, "01/01/2026 to", "from January to", "policy period is not"),
        (SAMPLE, "to 12/31/2026", "to 12/31/2025", "policy period ends before"),
        (SAMPLE, "| Named insured | Robin Vantreese |\n", "", "named insured is missing"),
        (SAMPLE, "| Residence premises |", "| Roof year |", "address is missing"),
        (SAMPLE, "type:** Declarations", "type:** Draft declarations", "document type is not"),
        (AMENDMENT, "- **Replaces:** JVM-DOC-HO-99001-2026\n", "", "replaces is missing"),
        (AMENDMENT, "Replaces:** JVM-DOC-HO-99001-2026", "Replaces:** earlier", "replaces does"),
        (AMENDMENT, "effective 03/04/2026", "effective soon", "does not give one effective"),
        (AMENDMENT, "effective 03/04/2026", "effective 13/04/2026", "effective date is not"),
    ],
)
def test_a_broken_header_is_refused_naming_the_file(tmp_path, source, old, new, reason):
    assert old in source
    path = write(tmp_path, source.replace(old, new), name="JVM-DOC-HO-broken.md")
    with pytest.raises(PolicyDocumentError) as error:
        load_policy_document(path)
    assert str(error.value).startswith("JVM-DOC-HO-broken.md: ")
    assert reason in str(error.value)


def test_a_refused_or_repeated_document_does_not_stop_the_others(tmp_path):
    (tmp_path / "corpus").mkdir()
    write(tmp_path, SAMPLE)
    write(tmp_path / "corpus", AMENDMENT, name="JVM-DOC-HO-99001-2026-A1.md")
    write(tmp_path / "corpus", SAMPLE, name="JVM-DOC-HO-99001-copy.md")
    write(tmp_path / "corpus", "nothing here", name="JVM-DOC-HO-empty.md")
    result = load_policy_documents(tmp_path)
    assert [d.document_id for d in result.documents] == [
        "JVM-DOC-HO-99001-2026",
        "JVM-DOC-HO-99001-2026-A1",
    ]
    assert result.documents[1].effective_date == date(2026, 3, 4)
    assert [r.file_name for r in result.refusals] == [
        "JVM-DOC-HO-99001-copy.md",
        "JVM-DOC-HO-empty.md",
    ]


def test_logs_hold_only_file_names_counts_and_reasons(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    write(tmp_path, SAMPLE)
    unreadable = SAMPLE.replace("12/01/2025", "Robin Vantreese")
    write(tmp_path, unreadable, name="JVM-DOC-HO-broken.md")
    bad_bytes = tmp_path / "JVM-DOC-HO-bytes.md"
    bad_bytes.write_bytes(SAMPLE.encode("utf-16"))
    load_policy_documents(tmp_path)
    assert caplog.messages == [
        "policy_document refused file=JVM-DOC-HO-broken.md "
        "reason=declarations issued is not a readable date",
        "policy_document refused file=JVM-DOC-HO-bytes.md reason=the file is not UTF-8 text",
        "policy_documents loaded=1 refused=2 passages=3",
    ]
    assert all(record.exc_info is None for record in caplog.records)


def test_loading_the_real_documents_logs_one_line_of_counts(caplog):
    caplog.set_level(logging.DEBUG)
    load_policy_documents()
    assert len(caplog.messages) == 1
    assert re.fullmatch(r"policy_documents loaded=215 refused=0 passages=\d+", caplog.messages[0])


def test_command_prints_counts_per_document_and_section(capsys):
    policy_passages.main()
    out = capsys.readouterr().out
    assert re.search(r"^ +23  JVM-DOC-HO-17254-2024$", out, re.MULTILINE)
    assert re.search(r"^ +164  Section I: Exclusions$", out, re.MULTILINE)
    assert "Total: 215 documents, " in out
    assert "$" not in out


def test_coverages_deductibles_and_conditions_split_per_bullet_or_row(by_id):
    passages = by_id["JVM-DOC-HO-20481-2026"].passages
    items = {}
    for passage in passages:
        items.setdefault(passage.section, []).append(passage.item)
    assert items["Section I: Property coverages"] == [
        "Coverage A, Dwelling",
        "Coverage B, Other structures",
        "Coverage C, Personal property",
        "Coverage D, Loss of use",
    ]
    assert items["Section I: Conditions"] == [
        "Duties after loss",
        "Deductible",
        "Loss settlement",
        "Suit against us",
    ]
    assert items["Section II: Liability coverages"] == ["Coverage E", "Coverage F"]
    assert items["Deductibles"] == ["All perils"]
    assert len(items["Coverages and limits"]) == 6
    assert items["Section I: Exclusions"] == [""]  # Not split.

    (garage,) = [p for p in passages if p.item == "Coverage B, Other structures"]
    assert garage.passage_id.endswith("#section-i-property-coverages-coverage-b-other-structures")
    assert garage.text.splitlines()[0] == (
        "JVM-DOC-HO-20481-2026 | Homeowners | Section I: Property coverages"
    )
    assert "a detached garage or shed" in garage.text
    assert "Coverage A" not in garage.text
    assert garage.title == "Section I: Property coverages: Coverage B, Other structures"


def test_each_row_keeps_the_table_header(by_id):
    passages = by_id["JVM-DOC-HO-20481-2026"].passages
    (row,) = [p for p in passages if p.item == "B. Other structures"]
    assert "| Coverage | Limit |\n| --- | --- |\n| B. Other structures |" in row.text
    assert "A. Dwelling" not in row.text


def test_splitting_loses_no_line(tmp_path, loaded):
    text = SAMPLE.replace(
        "Tell us within 60 days.",
        "These apply to every loss.\n\n- **Notice:** tell us.\n  In writing.\n- Keep records\n\n"
        "A closing line.",
    )
    conditions = load_policy_document(write(tmp_path, text)).passages[-2:]
    assert [p.item for p in conditions] == ["Notice", ""]
    assert [p.passage_id.split("#")[1] for p in conditions] == [
        "section-i-conditions-notice",
        "section-i-conditions",
    ]
    assert all("These apply to every loss." in p.text for p in conditions)
    assert "In writing." in conditions[0].text
    assert "A closing line." in conditions[1].text

    for document in loaded.documents:
        (path,) = POLICY_DOCUMENTS_DIR.rglob(f"{document.document_id}.md")
        held = {line for passage in document.passages for line in passage.text.splitlines()}
        body = path.read_text(encoding="utf-8").split("## Declarations", 1)[1].splitlines()
        lost = [
            line
            for line in body
            if line.strip()
            and line not in held
            and not line.startswith(("| Named insured", "| Residence", "| Garaging"))
        ]
        # Only lines where a part of the name was masked may differ.
        assert all(
            any(part in line for part in personal_details()[document.document_id][0].split())
            for line in lost
        )
