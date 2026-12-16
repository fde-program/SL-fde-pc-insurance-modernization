"""Tell a line that reports policy wording from one that applies it to this loss.

See docs/tickets/week2-04-passage-citations.md and docs/adr/0002-human-authority.md. "The
policy says damage from a branch thrown by wind is covered as windstorm" reports. "This loss
is covered under Coverage B" decides, and people decide claims.

A coverage verdict is refused unless the line is a report: it opens with the policy as its
subject, points at nothing on this claim, draws no conclusion, and every "the garage" or
"the roof" in it stands in the cited passage. These are pattern rules, not understanding:
they can't tell whether a report is accurate, so each one links to the passage.

A duty or deadline the model states without naming the policy ("You must give notice within
60 days") is shown as "The policy says: ...", and is then held to the same rules.
"""

from __future__ import annotations

import re

from app.modernization.claim_summary import (
    BRACKET_RE,
    DATE_RE,
    DECISION_WORD_RE,
    DIRECTIVE_RE,
    DURATION_RE,
    LINE_MARK_RE,
    RECORD_ID_RE,
    RECORDS_CHECK_RE,
    has_money,
)

_POLICY_NOUN = (
    r"(?:policy(?:['’]s)?(?:\s+(?:wording|document|form|exclusions?|conditions?))?|wording"
    r"|endorsement|exclusions?|conditions?|section\s+i+)"
)
_NOT = r"(?:(?:does|do|did)\s+not\s+|(?:doesn|don|didn)['’]t\s+)?"
_COVER_VERB = r"(?:covers?|insures?|excludes?|appl(?:y|ies)|extends?)"
_SAY_VERB = r"(?:say|state|provide|read|define|describe|list|require|explain|note|give|set|allow)s?"
_LEAD = (
    r"^(?:the\s+|this\s+)?(?:(?:homeowners|auto|oregon|washington|pennsylvania|amendatory)\s+)*"
    rf"{_POLICY_NOUN}\s+{_NOT}"
)
REPORT_LEAD_RE = re.compile(
    rf"{_LEAD}(?:{_SAY_VERB}\b(?:\s+that\b)?[\s:,\"“]*|(?={_COVER_VERB}\b))", re.IGNORECASE
)
_FILLER = r"(?:(?!whether\b|if\b)[\w’'-]+\s+)"
VERDICT_RE = re.compile(
    # "is covered", "is probably not excluded", but not "is covered with a tarp".
    rf"\b(?:is|are|was|were|be|been|not|\w+n['’]t|appears?|seems?|looks?)\s+{_FILLER}{{0,3}}?"
    r"(?:covered|excluded|uncovered|uninsured|ineligible)\b"
    r"(?!\s+(?:with|in)\b(?!\s+(?:full|part|this|the\s+policy)\b))"
    r"|\bnot\s+insured\b|\bqualif(?:y|ies)\b|\bqualified\s+(?:for|as|under)\b"
    r"|\b(?:falls?|falling|comes?)\s+(?:\w+\s+)?(?:under|within|outside)\b"
    r"|\bcounts?\s+as\b|\b(?:under|within)\s+coverage\s+[a-f]\b"
    r"|\b(?:is|are|was|were)\s+(?:an?\s+)?coverage\s+[a-f]\b"
    r"|\b(?:policy|coverages?(?:\s+[a-f])?|endorsement|exclusions?|section\s+i+|insurance"
    r"|insurer|deductible|wording|we)\s+(?:(?:does|do|did|would|will|should|may|might|could"
    rf"|can|also|not|likely|probably|clearly)\s+|\w+n['’]t\s+)*{_COVER_VERB}\b"
    r"|\bthere\s+is\s+(?:no\s+)?(?:\w+\s+)?coverage\s+(?:for|under)\b",
    re.IGNORECASE,
)
# "The records do not say whether the loss is covered" leaves the question open.
OPEN_QUESTION_RE = re.compile(r"\b(?:whether|if)\b[^.,;:]*$", re.IGNORECASE)
_POLICY_THING = (
    r"(?:policy|wording|section|form|endorsement|coverages?|rules?|exclusions?|conditions?"
    r"|document|passage)"
)
_LOSS_THING = (
    r"(?:loss|claim|damage|garage|roof|house|home|property|incident|accident|event|case|fence"
    r"|shed|car|vehicle|building|dwelling|tree|branch|leak)"
)
THIS_CLAIM_RE = re.compile(
    rf"\b(?:this|these|those)\b(?!\s+{_POLICY_THING}\b)|\bhere\b|\[policyholder\]|JVM-(?:CL|EV)-"
    rf"|\b(?:your|my|our|his|her|their)\s+(?:\w+\s+){{0,2}}?{_LOSS_THING}\b"
    r"|\b(?:reported|current)\s+(?:loss|claim|damage)\b",
    re.IGNORECASE,
)
CONCLUSION_RE = re.compile(
    r"\b(?:so|therefore|thus|hence|meaning|which\s+means|as\s+a\s+result|because|since"
    r"|accordingly|consequently)\b",
    re.IGNORECASE,
)
DEFINITE_RE = re.compile(r"(?:\b(\w+)\s+)?\bthe\s+(\w+)", re.IGNORECASE)
POLICY_NOUN_RE = re.compile(rf"{_POLICY_THING}|declarations|limits?|deductible", re.IGNORECASE)
# In a line with no verdict and no decision word, these name nothing on this claim.
GENERAL_NOUN_RE = re.compile(
    r"loss|damage|property|insured|policyholder|insurer|company|date", re.IGNORECASE
)
DUTY_SUBJECT_RE = re.compile(
    r"^(?:you|(?:the|an)\s+insured|(?:the\s+)?policyholders?|notice)\s", re.IGNORECASE
)
# Other words for the duty to give notice, which a passage states as "give us notice".
NOTICE_VERB_RE = re.compile(
    r"(?:be\s+)?(?:notif(?:y|ied)|tell|inform|report(?:ed)?)", re.IGNORECASE
)
NOTICE_DUTY_RE = re.compile(r"\bgive us notice\b|\btell us\b")
# What a passage says when it rules a cause of loss out.
RULES_OUT_RE = re.compile(r"\bdo not (?:insure|cover|pay)\b|\b(?:not covered|excluded)\b")
# Words for a line of coverage rather than a cause of loss.
COVERAGE_LINE_RE = re.compile(
    r"\b(?:coverages?|limits?|deductibles?|dwelling|structures?|insurance|uninsured"
    r"|underinsured)\b",
    re.IGNORECASE,
)
# A line about the wording, so it needs a passage citation.
MENTION_RE = re.compile(
    r"\b(?i:coverage)\s+[A-F]\b|\b(?i:section\s+i+)\b|\b(?i:policy\s+wording|exclusions?"
    r"|endorsements?|under\s+the\s+policy)\b"
)


def _clean(raw_line: str) -> str:
    line = BRACKET_RE.sub(" ", RECORD_ID_RE.sub(" ", raw_line)).replace("**", "")
    return " ".join(LINE_MARK_RE.sub("", line).split())


def mentions_wording(raw_line: str) -> bool:
    line = _clean(raw_line)
    return bool(REPORT_LEAD_RE.match(line) or MENTION_RE.search(line))


def _why_not_about_the_policy(raw_line: str) -> str:
    """A fixed code for why the line is not purely about the policy, or "" if it is."""
    line = _clean(raw_line)
    if not REPORT_LEAD_RE.match(line):
        return "no_policy_lead"
    if CONCLUSION_RE.search(line):
        return "draws_conclusion"
    # The citations themselves are gone from ``line``; a masked name is not.
    if THIS_CLAIM_RE.search(line) or "[policyholder]" in raw_line.lower():
        return "names_this_claim"
    return ""


def _about_the_policy(raw_line: str) -> str | None:
    """What follows "The policy says", or None if the line is not purely about the policy."""
    if _why_not_about_the_policy(raw_line):
        return None
    line = _clean(raw_line)
    lead = REPORT_LEAD_RE.match(line)
    return line[lead.end() :] if lead else None


def _verdict(text: str) -> re.Match[str] | None:
    for match in VERDICT_RE.finditer(text):
        if not OPEN_QUESTION_RE.search(text[: match.start()]):
            return match
    return None


def _in_passage(phrase: str, wording: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(phrase.lower())}(?!\w)", wording) is not None


def _grounded(rest: str, wording: str, with_verdict: bool, general: bool = False) -> bool:
    """Every definite thing the line names ("the garage") stands in the passage.

    Beside a verdict, the word before it must match too ("to the dwelling"), and a line
    may open with "the ..." only if the passage holds that whole statement.
    """
    for match in DEFINITE_RE.finditer(rest):
        before, noun = match.groups()
        if POLICY_NOUN_RE.fullmatch(noun) or (general and GENERAL_NOUN_RE.fullmatch(noun)):
            continue
        if not with_verdict:
            phrase = f"the {noun}"
        elif before:
            phrase = f"{before} the {noun}"
        else:
            phrase = rest[match.start() :].rstrip(' ."”')
        if not _in_passage(phrase, wording):
            return False
    return True


def applies_to_loss(raw_line: str, wording: str | None) -> bool:
    """True if the line gives a coverage verdict that is not a report of policy wording.

    ``wording`` is the passage text to hold the line to, or None when it cites a passage
    it may not; such a line is dropped later, so only its form is checked.
    """
    line = _clean(raw_line)
    if _verdict(line) is None:
        return False
    rest = _about_the_policy(raw_line)
    if rest is None or DATE_RE.search(rest):
        return True
    return wording is not None and not _grounded(rest, _flat(wording), with_verdict=True)


def reports_wording(raw_line: str, wording: str | None) -> bool:
    """True if the line only reports the passages it cites, so words that would steer a
    decision elsewhere ("settled at actual cash value", "must give notice") are the
    policy's own. Each such word has to stand in the passage, and no money may appear."""
    return not why_not_a_report(raw_line, wording)


def why_not_a_report(raw_line: str, wording: str | None) -> str:
    """A fixed code, never any of the line, or "" if it is a report."""
    rest = _about_the_policy(raw_line)
    if rest is None:
        return _why_not_about_the_policy(raw_line)
    if has_money(rest):
        return "holds_money"
    if wording is None:
        return ""
    flat = _flat(wording)
    if not all(_in_passage(match.group(), flat) for match in DECISION_WORD_RE.finditer(rest)):
        return "decision_word_not_in_passage"
    if not all(_duty_in_passage(match, flat) for match in DIRECTIVE_RE.finditer(rest)):
        return "duty_not_in_passage"
    verdict = _verdict(_clean(raw_line)) is not None
    general = not verdict and not DECISION_WORD_RE.search(rest)
    if not _grounded(rest, flat, with_verdict=verdict, general=general):
        return "thing_not_in_passage"
    return ""


def _duty_in_passage(directive: re.Match[str], flat: str) -> bool:
    action = directive.group("action")
    if NOTICE_VERB_RE.fullmatch(action) and NOTICE_DUTY_RE.search(flat):
        return True
    return bool(RECORDS_CHECK_RE.fullmatch(action)) or _in_passage(action.split()[-1], flat)


def attribute_duty(raw_line: str) -> str:
    """Put "The policy says:" before a bare duty or deadline; return other lines unchanged.

    Call it only on a line that cites policy passages and nothing else. A line with a
    verdict or a decision word is left alone, so it is never made to look like a report.
    """
    line = _clean(raw_line)
    if (
        not DUTY_SUBJECT_RE.match(line)
        or not (DIRECTIVE_RE.search(line) or DURATION_RE.search(line))
        or DECISION_WORD_RE.search(line)
        or _verdict(line) is not None
    ):
        return raw_line
    return f"The policy says: {LINE_MARK_RE.sub('', raw_line).replace('**', '')}"


def reports_exclusion(raw_line: str, wording: str | None) -> bool:
    """True if the line reports a cause of loss that its own passage rules out.

    "Seepage over 14 days is not covered" is policy wording. "There is no dwelling
    coverage" is about what the claim's snapshot holds, so it never counts.
    """
    return (
        wording is not None
        and RULES_OUT_RE.search(_flat(wording)) is not None
        and COVERAGE_LINE_RE.search(_clean(raw_line)) is None
        and reports_wording(raw_line, wording)
    )


def _flat(wording: str) -> str:
    return " ".join(wording.lower().replace("**", "").split())
