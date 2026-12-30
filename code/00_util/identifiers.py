"""
Identifiers of Commission decisions and EU court cases: finding them in
text, writing them in one standard form, and turning them into keys that
can be compared between the Commission and Court tables.

Commission identifiers
----------------------
A decision can be referred to in four ways:

=====================  ==============================  ===================
kind                   examples                        standard form
=====================  ==============================  ===================
case number            IV/26.760, COMP/37.792,         IV/26.760,
                       AT.39904, COMP/F-2/32.432       AT.39904,
                                                       COMP/F-2/32.432
published reference    82/861/EEC, 2003/706/EC         82/861/EEC
CELEX number           31982D0861                      31982D0861
formal C-number        C(2002) 5087 final              C(2002) 5087
=====================  ==============================  ===================

A case number names an administrative *case*, which can lead to several
decisions; the other three name one *decision*. A published reference and a
CELEX number of the same decision give the same key, e.g.
``82/861/EEC`` and ``31982D0861`` both give ``("decision", "1982:861")``.

Two layers:

* ``find_commission_references(text)`` finds candidate references in court
  documents (03_matching/01). The patterns tolerate OCR breaks and odd
  spacing; they aim at recall, so a later step must check the hits. A case
  number is returned at several levels (found, normalised, candidate without
  sub-series, digits with and without suffix; Section 1), a published
  reference with the kind of act named before it (decision, directive, ...).
* ``case_keys``, ``decision_keys`` and ``keys_for_value`` turn a table cell
  into comparable keys (03_matching/03, 04): a case number becomes its
  digits without leading zeros (``IV/26.760`` -> ``26760``), a decision
  becomes ``year:number``.

Court case numbers
------------------
``parse_court_case_number("T-41/96 R")`` splits a docket into prefix,
number, year and suffix and builds the sortable key
``1996/0041/T/R/`` used in 02_court. ``docket_keys`` extracts comparable
docket strings (``C-6/72``) from free text such as the CGS2004 workbook.
``find_court_references(text)`` finds court case numbers in court and
Commission documents (05_citation_network; Section 3): prefixed numbers
(``C-12/85``, ``T-201/04 P``) and, after a word for "case", unprefixed ones
(``Case 12/85``), with further numbers of a list.

Two-digit years
---------------
Published references used two-digit years until 1998 (``98/531/EC``) and
four digits from 1999 (``1999/60/EC``); court dockets still use two digits
(``T-41/96``, ``C-413/14``). ``expand_year`` reads 50-99 as 1950-1999 and
00-49 as 2000-2049.
"""

from __future__ import annotations

import re
from typing import Any

__all__ = [
    "COMMISSION_CASE_RE", "DECISION_OJ_REFERENCE_RE", "CELEX_DECISION_RE", "REFERENCE_FAMILIES",
    "NON_DECISION_INSTRUMENTS", "case_reference_parts", "instrument_before",
    "find_commission_references", "expand_year", "split_aliases",
    "case_keys", "case_suffix_keys", "published_pairs", "celex_pairs", "formal_pairs",
    "decision_keys", "keys_for_value", "oj_reference_to_celex",
    "normalize_celex", "complete_celex", "parse_court_case_number",
    "court_internal_key", "normalize_court_suffix", "docket_keys",
    "COURT_REFERENCE_TYPES", "court_case_reference", "find_court_references",
]

DASHES = "‐‑‒–—−\x96\x97"   # \x96/\x97: Windows dashes left by a wrong text decoding
_DASH_RE = re.compile(f"[{DASHES}]")


def _text(value: Any) -> str:
    if value is None:
        return ""
    try:
        if value != value:  # NaN
            return ""
    except Exception:
        pass
    return str(value).strip()


def expand_year(year: int | str, *, pivot: int = 50) -> int:
    """Four-digit year: 50-99 -> 19xx, 00-49 -> 20xx; 4-digit years unchanged."""
    year = int(year)
    if year >= 100:
        return year
    return 1900 + year if year >= pivot else 2000 + year


# ==========================================================================
# 1. Finding Commission references in court documents (03_matching/01)
# ==========================================================================
#
# A case number is read at three levels:
#
#   found       the text as it stands      "!V | 33.133-A", "COMP/E-3/34.117"
#   normalised  cleaned, nothing dropped   "IV/33.133-A",   "COMP/E-3/34.117"
#   candidate   prefix, number, suffix     "IV/33.133-A",   "COMP/34.117"
#   key         digits only                "33133",         "34117"
#   key+suffix  digits and suffix          "33133-A",       ""
#
# The sub-series (E-3, F-1, A) names the Commission unit, not the case, so the
# candidate drops it. The suffix (A, B, ...) names one act of a case with
# several acts (Soda-ash, IV/33.133-A to -D), so it is kept where present.
#
# Extraction errors that the patterns tolerate:
#   spaces and line breaks around separators and dots   IV / 33 . 133
#   one break inside an undotted number                 IV/26 760
#   unusual hyphens and dashes                          COMP/E‐3/..., IV – 31.865
#   a comma as thousands separator                      IV/33,133
#   OCR forms of IV (only before a dotted number)       !V | 33.133, lV/33.133
# and false hits that they reject:
#   Roman numerals followed by a paragraph number       Annex IV.\n71, IV.24
#   AT with fewer than five digits                      AT.\n99
#   a title after a dash, read as a suffix              AT.39686 – Cephalon, A++

_DASH = "\\-‐‑‒–—−\x96\x97"
# Middle dots used as the decimal point in old typesetting and OCR: IV/28·851.
_MIDDOT = "·∙⋅"
_CASE_RE = re.compile(
    rf"""
    (?<![A-Za-z0-9])
    (?-i:
        (?P<prefix>(?i:COMP)|IV|AT)                  # IV and AT upper case only: "at 12.500" is prose
      | (?P<ocr>[!|lI1]\s?V)                         # OCR forms of IV
    )
    (?P<sep>\s*[./{_DASH}|\\]\s*|\s+)              # separator (a space alone: AT and COMP only)
    (?:(?P<section>[A-Z](?:\s*[{_DASH}]\s*)?\d?)\s*/\s*   # leading sub-series: COMP/E-3/, IV/F-1/
       |(?P<oldsec>[A-Z])\s*[{_DASH}]\s*(?=\d))           # old form IV/A-00061
    ?
    (?P<number>
        \d{{1,2}}\s*[.{_MIDDOT}]\s*\d{{3,5}}(?:[.{_MIDDOT}]\d{{1,3}})?   # 33.133, 28·851, 26.760.1 (not "33.133. 38")
      | \d{{1,2}},\d{{3}}(?!\d)                       # 33,133
      | \d{{1,2}}\s+\d{{3,5}}(?!\d)                   # 26 760 (break inside the number)
      | \d{{2}}\s*[/{_DASH}]\s*\d{{3}}(?!\d)           # 31-741, 33/133 (hyphen or slash for the dot)
      | \d{{2,6}}                                     # 33133, 61
    )
    (?:(?:\s*[{_DASH}]\s*|)(?-i:(?P<suffix>[A-H]))(?![A-Za-z0-9+]|[{_DASH}]\d))?   # suffix -A, A
    (?:\s*/\s*(?P<trail>[A-Z][{_DASH}]?\d)(?![A-Za-z0-9/])|(?P<glued>[A-Z][{_DASH}]\d)(?![A-Za-z0-9/]))?   # trailing /E-4 or E-4
    (?![A-Za-z0-9]|[.{_MIDDOT}]\d)
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Further numbers of a list after a case number: "IV/31.370 and 31.446",
# "COMP/C-1/37.451, 37.578, 37.579". Only dotted numbers, so that
# "paragraphs 33 and 34" is never read as a list.
_LIST_NEXT_RE = re.compile(
    rf"""
    \s*(?:,|;|&|\band\b|\bet\b|\bund\b|\ben\b|\by\b|\be\b)\s*
    (?P<number>\d{{2}}\s*[.,{_MIDDOT}]\s*\d{{3}})
    (?:(?:\s*[{_DASH}]\s*|)(?-i:(?P<suffix>[A-H]))(?![A-Za-z0-9+]|[{_DASH}]\d))?
    (?![A-Za-z0-9]|[.{_MIDDOT}]\d)
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Published decision references with a treaty suffix: 98/531/EC, 2003/706/EC,
# and the German, French and Dutch forms (98/531/EG, 98/531/CE, 89/22/EWG).
DECISION_OJ_REFERENCE_RE = re.compile(
    r"""
    (?<![A-Za-z0-9])
    (?P<part1>\d{1,4})
    \s*/\s*
    (?P<part2>\d{1,4})
    \s*/\s*
    (?P<suffix>EEC|EWG|CEE|EEG|ECSC|EGKS|CECA|EURATOM|EC|EG|CE|EU|UE)
    (?![A-Za-z0-9])
    """,
    re.IGNORECASE | re.VERBOSE,
)

# CELEX numbers of decisions only (sector 3, type D): 31998D0531.
CELEX_DECISION_RE = re.compile(
    r"""
    (?<![A-Za-z0-9])
    3
    (?P<year>\d{4})
    D
    (?P<number>\d{4})
    (?![A-Za-z0-9])
    """,
    re.IGNORECASE | re.VERBOSE,
)

# The kind of act a published reference names, from the nearest word before it
# (within 40 characters and the same sentence): "Directive 2006/112/EC" is a
# directive, "Commission Decision 98/531/EC" a decision. Singular and plural
# forms are both listed ("Richtlinien 2001/24/EG, 2002/47/EG").
_INSTRUMENT_WORDS = {
    "decision": "decision", "entscheidung": "decision", "beschluss": "decision", "décision": "decision",
    "beschikking": "decision", "decisión": "decision", "decisione": "decision",
    "decisions": "decision", "entscheidungen": "decision", "beschlüsse": "decision", "décisions": "decision",
    "beschikkingen": "decision", "decisiones": "decision", "decisioni": "decision",
    "directive": "directive", "richtlinie": "directive", "richtlijn": "directive", "directiva": "directive",
    "direttiva": "directive",
    "directives": "directive", "richtlinien": "directive", "richtlijnen": "directive", "directivas": "directive",
    "direttive": "directive",
    "regulation": "regulation", "verordnung": "regulation", "règlement": "regulation", "verordening": "regulation",
    "reglamento": "regulation", "regolamento": "regulation",
    "regulations": "regulation", "verordnungen": "regulation", "règlements": "regulation",
    "verordeningen": "regulation", "reglamentos": "regulation", "regolamenti": "regulation",
    "recommendation": "recommendation", "empfehlung": "recommendation", "recommandation": "recommendation",
    "recommendations": "recommendation", "empfehlungen": "recommendation", "recommandations": "recommendation",
}
# Between two items of a list of published references: a comma, "and" or "or"
# in the languages of the Courts ("Directives 2001/24/EC, 2002/47/EC and 2013/36/EU").
_OJ_LIST_GAP_RE = re.compile(
    r"\s*(?:,|&|\b(?:and|und|et|en|y|e|or|oder|ou|o|of)\b)\s*(?:\b(?:and|und|et|en|y|e|or|oder|ou|o|of)\b\s*)?",
    re.IGNORECASE)
_INSTRUMENT_RE = re.compile(r"(?i)\b(" + "|".join(sorted(_INSTRUMENT_WORDS, key=len, reverse=True)) + r")\b")
NON_DECISION_INSTRUMENTS = {"directive", "regulation", "recommendation"}

_COMMISSION_WORD_RE = re.compile(r"\bCommission\b", re.IGNORECASE)
_DECISION_WORD_RE = re.compile(r"\bDecision\b", re.IGNORECASE)
_PREFIX_FORM = {"IV": "IV/", "COMP": "COMP/", "AT": "AT."}


# Two digits, a hyphen or slash, three digits: the dot of a case number written otherwise (IV/31-741, IV/33/133).
_JOINED_NUMBER_RE = re.compile(rf"\d{{2}}\s*[/{_DASH}]\s*\d{{3}}")


def _clean_number(raw: str) -> str:
    """``33 . 133`` -> ``33.133``; ``33,133``, ``28·851``, ``31-741`` and ``33/133`` -> ``33.133``, ``28.851``,
    ``31.741``, ``33.133``; ``26 760`` -> ``26760``."""
    number = re.sub(r"\s+", "", raw).replace(",", ".")
    number = re.sub(f"[{_MIDDOT}]", ".", number)
    if _JOINED_NUMBER_RE.fullmatch(number):
        number = re.sub(f"[/{_DASH}]", ".", number)
    return number


def _clean_section(raw: str | None) -> str:
    return _DASH_RE.sub("-", re.sub(r"\s+", "", raw or "")).upper()


def case_reference_parts(match: re.Match) -> dict[str, Any] | None:
    """The levels of one case-number hit, or None if the hit is rejected."""
    raw_sep = match.group("sep")
    ocr = match.group("ocr") is not None
    prefix = "IV" if ocr else match.group("prefix").upper()
    number = _clean_number(match.group("number"))
    digits = re.sub(r"\D", "", number).lstrip("0")
    # A hyphen or slash in place of the dot counts as the number itself, not as the stronger
    # evidence of a dot: OCR forms and OCR separators still require a real dot.
    dotted = "." in number and not _JOINED_NUMBER_RE.fullmatch(re.sub(r"\s+", "", match.group("number")))
    sep = raw_sep.strip()

    if len(digits) < 2:
        return None
    before = match.string[max(0, match.start() - 6):match.start()]
    if before.endswith("/") and not (prefix == "AT" and before.upper().endswith("COMP/")):
        return None                                # ECDC/CA/IV/2010, EMA/COMP/453124; COMP/AT.39595 is kept
    if not sep and prefix == "IV":                 # "IV 33133": too often a Roman numeral
        return None
    if not sep and prefix == "COMP" and not dotted:
        return None
    if sep in {"|", "\\"} and not dotted:          # OCR separators only before a dotted number
        return None
    if ocr and not dotted:
        return None
    if prefix == "IV" and sep == "." and not dotted and ("\n" in raw_sep or len(digits) < 5):
        return None                                # Annex IV.\n71, Appendix IV.24
    if prefix == "AT" and len(digits) != 5:
        return None                                # AT numbers have five digits

    section = _clean_section(match.group("section") or match.group("oldsec"))
    trail = _clean_section(match.group("trail") or match.group("glued"))
    suffix = (match.group("suffix") or "").upper()
    head = _PREFIX_FORM[prefix]
    normalized = head + (f"{section}/" if section and match.group("section") else
                         f"{section}-" if section else "") + number
    normalized += f"-{suffix}" if suffix else ""
    normalized += f"/{trail}" if trail else ""
    candidate = head + number + (f"-{suffix}" if suffix else "")
    return {
        "reference_normalized": normalized,
        "reference_candidate": candidate,
        "reference_key": digits,
        "reference_key_suffix": f"{digits}-{suffix}" if suffix else "",
        "case_prefix": prefix,
        "case_section": section or trail,
        "case_suffix": suffix,
        "ocr_prefix": ocr,
    }


def _list_parts(first: dict[str, Any], number_raw: str, suffix_raw: str | None) -> dict[str, Any]:
    number = _clean_number(number_raw)
    digits = re.sub(r"\D", "", number).lstrip("0")
    suffix = (suffix_raw or "").upper()
    head = _PREFIX_FORM[first["case_prefix"]]
    section = first["case_section"]
    return {
        "reference_normalized": head + (f"{section}/" if section else "") + number + (f"-{suffix}" if suffix else ""),
        "reference_candidate": head + number + (f"-{suffix}" if suffix else ""),
        "reference_key": digits,
        "reference_key_suffix": f"{digits}-{suffix}" if suffix else "",
        "case_prefix": first["case_prefix"],
        "case_section": section,
        "case_suffix": suffix,
        "ocr_prefix": first["ocr_prefix"],
    }


def instrument_before(text: str, start: int, *, window: int = 40) -> str:
    """``decision``, ``directive``, ``regulation``, ``recommendation`` or ``""``:
    the nearest such word before ``start``, within ``window`` characters and the
    same sentence."""
    before = text[max(0, start - window):start]
    words = list(_INSTRUMENT_RE.finditer(before))
    if not words:
        return ""
    last = words[-1]
    if re.search(r"[.;:]\s", before[last.end():]):
        return ""
    return _INSTRUMENT_WORDS[last.group(1).lower()]


def find_commission_references(text: str, *, context_chars: int = 250) -> list[dict[str, Any]]:
    """Every candidate Commission reference in ``text``, one dict per hit.

    Keys: ``reference_type``, ``matched_text``, ``reference_normalized``,
    ``reference_candidate``, ``reference_key``, ``reference_key_suffix``,
    ``case_prefix``, ``case_section``, ``case_suffix``, ``ocr_prefix``,
    ``list_continuation``, ``instrument``, ``start_char``, ``end_char``,
    ``commission_nearby``, ``decision_nearby``, ``commission_and_decision_nearby``
    and ``context`` (the window of ``context_chars`` on each side, whitespace
    collapsed).
    """
    found: list[tuple[str, int, int, dict[str, Any], bool]] = []

    for match in _CASE_RE.finditer(text):
        parts = case_reference_parts(match)
        if parts is None:
            continue
        found.append(("decision_case_number", match.start(), match.end(), parts, False))
        position = match.end()
        while True:
            following = _LIST_NEXT_RE.match(text, position)
            if not following:
                break
            item = _list_parts(parts, following.group("number"), following.group("suffix"))
            found.append(("decision_case_number", following.start("number"), following.end(), item, True))
            position = following.end()

    # An item of a list of published references takes the instrument of the
    # item before it: in "Directives 2001/24/EC, 2002/47/EC and 2013/36/EU" all
    # three are directives, even where the word is further back than the window.
    previous_end, previous_instrument = None, ""
    for match in DECISION_OJ_REFERENCE_RE.finditer(text):
        normalized = f"{match.group('part1')}/{match.group('part2')}/{match.group('suffix').upper()}"
        in_list = previous_end is not None and bool(_OJ_LIST_GAP_RE.fullmatch(text, previous_end, match.start()))
        instrument = previous_instrument if in_list and previous_instrument else instrument_before(text, match.start())
        found.append(("decision_oj_reference", match.start(), match.end(), {
            "reference_normalized": normalized, "reference_candidate": normalized,
            "reference_key": normalized, "reference_key_suffix": "", "instrument": instrument,
        }, False))
        previous_end, previous_instrument = match.end(), instrument

    for match in CELEX_DECISION_RE.finditer(text):
        normalized = f"3{match.group('year')}D{match.group('number')}"
        found.append(("decision_celex", match.start(), match.end(), {
            "reference_normalized": normalized, "reference_candidate": normalized,
            "reference_key": normalized, "reference_key_suffix": "",
        }, False))

    hits: list[dict[str, Any]] = []
    for reference_type, start, end, parts, from_list in found:
        left = max(0, start - context_chars)
        right = min(len(text), end + context_chars)
        context = text[left:right]
        commission = bool(_COMMISSION_WORD_RE.search(context))
        decision = bool(_DECISION_WORD_RE.search(context))
        hits.append({
            "reference_type": reference_type,
            "matched_text": text[start:end],
            "reference_normalized": parts["reference_normalized"],
            "reference_candidate": parts["reference_candidate"],
            "reference_key": parts["reference_key"],
            "reference_key_suffix": parts["reference_key_suffix"],
            "case_prefix": parts.get("case_prefix", ""),
            "case_section": parts.get("case_section", ""),
            "case_suffix": parts.get("case_suffix", ""),
            "ocr_prefix": bool(parts.get("ocr_prefix", False)),
            "list_continuation": from_list,
            "instrument": parts.get("instrument", "") if reference_type == "decision_oj_reference" else "decision",
            "start_char": int(start),
            "end_char": int(end),
            "commission_nearby": commission,
            "decision_nearby": decision,
            "commission_and_decision_nearby": commission and decision,
            "context": re.sub(r"\s+", " ", context).strip(),
        })
    return hits


# Earlier names, kept for code that imports them.
COMMISSION_CASE_RE = _CASE_RE
REFERENCE_FAMILIES = [
    ("decision_case_number", _CASE_RE, None),
    ("decision_oj_reference", DECISION_OJ_REFERENCE_RE, None),
    ("decision_celex", CELEX_DECISION_RE, None),
]


# ==========================================================================
# 2. Comparable keys for table cells (03_matching/03 and 04)
# ==========================================================================

def split_aliases(value: Any) -> list[str]:
    """Split a cell holding several identifiers on ``|``, ``;`` or line breaks."""
    return [p.strip() for p in re.split(r"\s*[|;\n]+\s*", _text(value)) if p.strip()]


_CASE_PREFIX_RE = re.compile(
    r"(?i)(?<![A-Z0-9])(?:IV\s*[/.-]\s*(?:[A-Z]\s*[-/]\s*)?|"
    r"COMP\s*[/.-]\s*(?:(?:[A-Z](?:\s*[-‐‑‒–—−/]\s*)?\d+\s*/\s*)|(?:[A-Z]\s*[-/]\s*))?|"
    r"AT\s*[/.-]\s*)(\d{1,3}(?:[., ]\d{2,5})?|\d{4,6})(?!\d)"
)
_BARE_CASE_RE = re.compile(r"^\s*(\d{2,6}|\d{1,3}[., ]\d{2,5})(?:\s*/\s*[A-Z0-9 -]+)?\s*$", re.I)


def case_keys(value: Any, *, allow_bare: bool = False) -> set[str]:
    """Case numbers in a cell as digit strings without leading zeros.

    ``IV/26.760``, ``COMP/E-3/26.760`` and ``AT.26760`` all give ``"26760"``.
    With ``allow_bare=True`` a cell part that is only a number (``"37614"``,
    as in manifest case-number columns) counts too; leave it off for prose,
    where numbers are rarely case numbers.
    """
    out: set[str] = set()
    for part in split_aliases(value):
        for match in _CASE_PREFIX_RE.finditer(part):
            digits = re.sub(r"\D", "", match.group(1)).lstrip("0")
            if len(digits) >= 2:
                out.add(digits)
        if allow_bare:
            match = _BARE_CASE_RE.fullmatch(part)
            if match:
                digits = re.sub(r"\D", "", match.group(1)).lstrip("0")
                if len(digits) >= 2:
                    out.add(digits)
    return out


# Treaty suffixes in English, German, French and Dutch.
_PUBLISHED_RE = re.compile(
    r"(?i)(?<!\d)(\d{1,4})\s*/\s*(\d{1,4})\s*/\s*"
    r"(EEC|EWG|CEE|EEG|EC|EG|CE|EU|UE|ECSC|EURATOM|CECA)(?![A-Z0-9])"
)
_CELEX_PAIR_RE = re.compile(r"(?i)(?<![A-Z0-9])3((?:19|20)\d{2})D(\d{4})(?!\d)")
_FORMAL_RE = re.compile(r"(?i)\bC\s*\(\s*((?:19|20)\d{2})\s*\)\s*(\d{1,6})(?!\d)")


# A suffix after a case number in a table cell: "IV/33.133-A", "33133B", "ex-33133B".
_CASE_SUFFIX_RE = re.compile(
    r"(?i)(?<![A-Z0-9])(?:(?:IV|COMP|AT)\s*[/.\-]\s*(?:[A-Z](?:\s*-\s*)?\d?\s*/\s*)?|ex\s*-\s*)?"
    r"(\d{1,2}[.,]?\d{3}|\d{2,6})(?:\s*[-‐‑‒–—−]\s*|)(?-i:([A-H]))(?![A-Za-z0-9+])"
)


def case_suffix_keys(value: Any) -> set[str]:
    """Case numbers with their suffix as ``"33133-A"``: from ``IV/33.133-A``,
    ``IV/33.133 – A``, ``33133B`` or ``ex-33133B``. Empty if no suffix."""
    out: set[str] = set()
    for part in split_aliases(value):
        for match in _CASE_SUFFIX_RE.finditer(part):
            digits = re.sub(r"\D", "", match.group(1)).lstrip("0")
            if len(digits) >= 2:
                out.add(f"{digits}-{match.group(2).upper()}")
    return out


def published_pairs(value: Any) -> set[tuple[int, int]]:
    """``(year, number)`` of every published reference in a cell.

    ``97/404/EC`` -> (1997, 404); ``2003/569/EC`` -> (2003, 569). The older
    number-first form ``3855/91/ECSC`` -> (1991, 3855) is read only when the
    second part is 50-99; other reversed forms are not guessed.
    """
    pairs: set[tuple[int, int]] = set()
    for match in _PUBLISHED_RE.finditer(_text(value)):
        first, second = int(match.group(1)), int(match.group(2))
        if 1950 <= first <= 2030:
            pairs.add((first, second))
        elif 50 <= first <= 99:
            pairs.add((1900 + first, second))
        elif 0 <= first <= 26 and match.group(1).zfill(2) == match.group(1):
            pairs.add((2000 + first, second))
        elif 50 <= second <= 99:
            pairs.add((1900 + second, first))
    return pairs


def celex_pairs(value: Any) -> set[tuple[int, int]]:
    """``(year, number)`` of every decision CELEX number in a cell."""
    return {(int(m.group(1)), int(m.group(2))) for m in _CELEX_PAIR_RE.finditer(_text(value))}


def formal_pairs(value: Any) -> set[tuple[int, int]]:
    """``(year, number)`` of every Commission C-number, e.g. ``C(2002) 5087``."""
    return {(int(m.group(1)), int(m.group(2))) for m in _FORMAL_RE.finditer(_text(value))}


def decision_keys(*values: Any) -> set[tuple[str, str]]:
    """Keys naming individual decisions, from any number of cells.

    ``("decision", "1982:861")`` from a published reference or CELEX number,
    ``("formal", "2002:5087")`` from a C-number.
    """
    out: set[tuple[str, str]] = set()
    for value in values:
        out.update(("decision", f"{y}:{n}") for y, n in published_pairs(value))
        out.update(("decision", f"{y}:{n}") for y, n in celex_pairs(value))
        out.update(("formal", f"{y}:{n}") for y, n in formal_pairs(value))
    return out


def keys_for_value(value: Any, *, is_case_number: bool = False) -> set[tuple[str, str]]:
    """All keys in one cell, each tagged with its kind so kinds never collide.

    ``("case", "26760")`` for case numbers (bare numbers count only when
    ``is_case_number=True``, i.e. for case-number columns and for regex hits
    of type ``decision_case_number``) and ``("case_suffix", "33133-A")`` where
    a suffix is given, plus everything from ``decision_keys``.
    Same as ``keys_for_field`` in 03_matching/03.
    """
    out = decision_keys(value)
    if is_case_number:
        out.update(("case", key) for key in case_keys(value, allow_bare=True))
        out.update(("case_suffix", key) for key in case_suffix_keys(value))
    return out


def oj_reference_to_celex(reference: Any) -> str:
    """CELEX number of a published decision reference: ``82/301/EEC`` -> ``31982D0301``.

    Returns ``""`` if the value is not a single readable reference.
    """
    pairs = published_pairs(reference)
    if len(pairs) != 1:
        return ""
    year, number = next(iter(pairs))
    return f"3{year}D{number:04d}"


def normalize_celex(value: Any) -> str:
    """Upper-case CELEX with spaces and punctuation removed (``3 1982 d 0301`` -> ``31982D0301``)."""
    return re.sub(r"[^0-9A-Za-z]", "", _text(value)).upper()


def complete_celex(value: Any) -> str:
    """CELEX with a four-digit year; old two-digit forms are expanded
    (``382D0301`` -> ``31982D0301``). Other values are returned normalised."""
    celex = normalize_celex(value)
    if not celex or re.fullmatch(r"3\d{4}[A-Z]\d{4}", celex):
        return celex
    match = re.fullmatch(r"3(\d{2})([A-Z])(\d{4})", celex)
    if match:
        yy, letter, number = match.groups()
        return f"3{expand_year(yy)}{letter}{number}"
    return celex


# ==========================================================================
# 3. Court case numbers (02_court, 03_matching/04)
# ==========================================================================

_COURT_CASE_RE = re.compile(
    r"""
    (?P<prefix>[A-Z]{1,4})
    \s*[-–—]?\s*
    (?P<number>\d{1,4})
    \s*[/\-]\s*
    (?P<year>\d{2,4})
    (?P<suffix>(?:\s+[A-Z][A-Z0-9]*(?:[-_/][A-Z0-9]+)*)*)
    """,
    re.VERBOSE,
)


def normalize_court_suffix(suffix: Any) -> str:
    """Compact case suffix: ``" p dep"`` -> ``"P-DEP"``; empty if none."""
    text = _DASH_RE.sub("-", _text(suffix).upper())
    text = re.sub(r"\s+", "-", text)
    return text.strip("-/")


def court_internal_key(year: int | None, number: int | str | None, prefix: str | None, suffix: str = "") -> str | None:
    """Sortable key ``YYYY/NNNN/PREFIX/SUFFIX/`` (the suffix slot is kept
    when empty), e.g. ``1996/0041/T//``. None if a part is missing."""
    if year in (None, "") or number in (None, "") or not prefix:
        return None
    return f"{int(year):04d}/{str(int(number)).zfill(4)}/{prefix.strip().upper()}/{normalize_court_suffix(suffix)}/"


def parse_court_case_number(raw: Any) -> dict[str, Any]:
    """Split a court case number into its parts (02_court/01).

    ``"T-41/96 R"`` -> prefix ``T``, number 41, year 1996, suffix ``R``,
    ``case_number_clean`` ``T-41/96 R``, ``internal_key`` ``1996/0041/T/R/``.
    ``case_number_clean_status`` is ``ok``, ``missing_raw_case_number`` or
    ``no_case_number_pattern``.
    """
    empty = {
        "case_number_raw": None, "case_number_clean": None, "case_prefix": None,
        "case_suffix": "", "case_number_int": None, "case_number_padded": None,
        "case_year_raw": None, "case_year_full": None, "internal_key": None,
    }
    text = _text(raw)
    if not text:
        return {**empty, "case_number_clean_status": "missing_raw_case_number"}

    match = _COURT_CASE_RE.search(text.upper().replace("–", "-").replace("—", "-"))
    if not match:
        return {**empty, "case_number_raw": text, "case_number_clean_status": "no_case_number_pattern"}

    prefix = match.group("prefix")
    number = int(match.group("number"))
    year_raw = match.group("year")
    year_full = expand_year(year_raw) if len(year_raw) in (2, 4) else None
    year_2 = f"{year_full % 100:02d}" if year_full is not None else year_raw[-2:]
    suffix = normalize_court_suffix(match.group("suffix"))
    return {
        "case_number_raw": text,
        "case_number_clean": f"{prefix}-{number}/{year_2}" + (f" {suffix}" if suffix else ""),
        "case_prefix": prefix,
        "case_suffix": suffix,
        "case_number_int": number,
        "case_number_padded": f"{number:04d}",
        "case_year_raw": year_raw,
        "case_year_full": year_full,
        "internal_key": court_internal_key(year_full, number, prefix, suffix),
        "case_number_clean_status": "ok",
    }


_DOCKET_RE = re.compile(r"(?<![\w-])(?:(C|T|F)\s*[-‐‑–—]?\s*)?(\d+)\s*/\s*(\d{2,3})(?!\d)", re.I)


def docket_keys(value: Any, *, replacements: dict[str, str] | None = None) -> set[str]:
    """Comparable court dockets in a free-text cell: ``"C-6/72"``, ``"T-41/96"``.

    A docket without prefix gets ``C-`` only if its year is 50-88, i.e.
    before the Court of First Instance existed, so later T and C cases are
    never confused. ``replacements`` maps whole cell values to dockets
    before parsing (e.g. ``{"jun.72": "6/72"}`` for cells that Excel turned
    into dates, as in 03_matching/04).
    """
    text = _text(value)
    if replacements:
        text = replacements.get(text.lower(), text)
    out: set[str] = set()
    for match in _DOCKET_RE.finditer(text):
        prefix, number, year = match.groups()
        docket = f"{int(number)}/{year}"
        if prefix or (len(year) == 2 and 50 <= int(year) <= 88):
            docket = f"{(prefix or 'C').upper()}-{docket}"
        out.add(docket)
    return out


# ==========================================================================
# 3. Finding court case numbers in text (05_citation_network/01 and 03)
# ==========================================================================
#
# Two forms are recognised:
#
#   prefixed     C-12/85, T-201/04, F-45/10, C-123/21 P,      normalised to C-12/85, C-123/21 P
#                T 201/04, C.12/85, T-55/19 P-DEP
#   unprefixed   Case 12/85, Joined Cases 6/64 and 8/64,      normalised to 12/85
#                affaire 12/85, Rechtssache 12/85
#
# An unprefixed number is taken only after a word for "case" (English, French,
# German, Dutch, Italian, Spanish), so that dates and fractions are not read as
# cases. Further numbers of a list are read after either form ("Cases C-22/10
# and 23/10", "Joined Cases 56/64 and 58/64"); in a list after a prefixed
# number they take its prefix. The number and the year must be separated by a
# slash, dot or hyphen. The court decides the prefix for an unprefixed number
# only when it is matched (05_citation_network/05): C before 1989, when no
# General Court existed.

_COURT_SUFFIX = r"(?:P\s*[-‐‑‒–—]?\s*DEP|PPU|RENV|REV|INTP|DEP|RX|OP|EXT|P|R)"
_COURT_PREFIXED_RE = re.compile(
    rf"""
    (?<![A-Za-z0-9/])
    (?P<prefix>[CTF])
    \s*[-‐‑‒–—./]?\s*
    (?P<number>\d{{1,4}})
    \s*[/.\-‐‑‒–—]\s*
    (?P<year>\d{{2}})
    (?:\s+(?P<suffix>{_COURT_SUFFIX}))?
    (?![A-Za-z0-9/]|\.\d)
    """,
    re.VERBOSE,
)
_COURT_CASE_WORDS = (r"(?:joined\s+)?cases?|affaires?(?:\s+jointes)?|(?:verbundenen?\s+)?rechtssachen?"
                     r"|zaken|zaak|cause|causa|asuntos?")
_COURT_UNPREFIXED_RE = re.compile(
    rf"""
    (?P<cue>\b(?:{_COURT_CASE_WORDS})\s+(?:nos?\.?\s*|n[°º]\s*)?)
    (?P<number>\d{{1,4}})
    \s*[/.\-‐‑‒–—]\s*
    (?P<year>\d{{2}})
    (?:\s+(?P<suffix>{_COURT_SUFFIX}))?
    (?![A-Za-z0-9/])
    """,
    re.IGNORECASE | re.VERBOSE,
)
# A further item of a list: ", 58/64", "and 58/64", "et C-58/64", "to 25/10".
_COURT_LIST_NEXT_RE = re.compile(
    rf"""
    \s*(?:,|;|\band\b|\bet\b|\bund\b|\ben\b|\be\b|\by\b|\bto\b|\bà\b|\bbis\b)\s*
    (?:(?P<prefix>[CTF])\s*[-‐‑‒–—]\s*)?
    (?P<number>\d{{1,4}})
    \s*/\s*
    (?P<year>\d{{2}})
    (?:\s+(?P<suffix>{_COURT_SUFFIX}))?
    (?![A-Za-z0-9/])
    """,
    re.IGNORECASE | re.VERBOSE,
)
COURT_REFERENCE_TYPES = ("court_case_number_prefixed", "court_case_number_legacy_unprefixed")


def court_case_reference(prefix: str, number: str, year: str, suffix: str = "") -> str:
    """The standard form of a court case number: ``C-12/85``, ``C-123/21 P``, ``12/85``."""
    reference = f"{int(number)}/{year}"
    if prefix:
        reference = f"{prefix.upper()}-{reference}"
    suffix = normalize_court_suffix(suffix)
    return f"{reference} {suffix}" if suffix else reference


def find_court_references(text: str, *, context_chars: int = 250) -> list[dict[str, Any]]:
    """Every candidate court case number in ``text``, one dict per hit.

    Keys: ``reference_type`` (``court_case_number_prefixed`` or
    ``court_case_number_legacy_unprefixed``), ``matched_text``,
    ``reference_normalized`` (``C-12/85``, ``C-123/21 P``, ``12/85``),
    ``court_prefix``, ``court_number``, ``court_year``, ``court_suffix``,
    ``list_continuation``, ``start_char``, ``end_char`` and ``context``.
    """
    found: dict[int, tuple[str, int, int, str, str, str, str, bool]] = {}

    def follow_list(position: int, prefix: str) -> None:
        while True:
            item = _COURT_LIST_NEXT_RE.match(text, position)
            if not item:
                return
            item_prefix = (item.group("prefix") or prefix).upper()
            kind = COURT_REFERENCE_TYPES[0] if item_prefix else COURT_REFERENCE_TYPES[1]
            start = item.start("prefix") if item.group("prefix") else item.start("number")
            found.setdefault(start, (kind, start, item.end(), item_prefix, item.group("number"),
                                     item.group("year"), item.group("suffix") or "", True))
            position = item.end()

    for match in _COURT_PREFIXED_RE.finditer(text):
        prefix = match.group("prefix").upper()
        found[match.start()] = (COURT_REFERENCE_TYPES[0], match.start(), match.end(), prefix,
                                match.group("number"), match.group("year"), match.group("suffix") or "", False)
        follow_list(match.end(), prefix)
    for match in _COURT_UNPREFIXED_RE.finditer(text):
        start = match.start("number")
        found.setdefault(start, (COURT_REFERENCE_TYPES[1], start, match.end(), "",
                                 match.group("number"), match.group("year"), match.group("suffix") or "", False))
        follow_list(match.end(), "")

    hits = []
    for kind, start, end, prefix, number, year, suffix, from_list in sorted(found.values(), key=lambda v: v[1]):
        left, right = max(0, start - context_chars), min(len(text), end + context_chars)
        hits.append({
            "reference_type": kind,
            "matched_text": text[start:end],
            "reference_normalized": court_case_reference(prefix, number, year, suffix),
            "court_prefix": prefix,
            "court_number": str(int(number)),
            "court_year": year,
            "court_suffix": normalize_court_suffix(suffix),
            "list_continuation": from_list,
            "start_char": int(start),
            "end_char": int(end),
            "context": re.sub(r"\s+", " ", text[left:right]).strip(),
        })
    return hits


# Checks carried over from 03_matching/03; they run on import and fail loudly
# if an edit changes how identifiers are read.
assert case_keys("IV/37.614") == {"37614"}
assert case_keys("COMP/E-3/23.641") == {"23641"}
assert case_keys("IV/A-00061") == {"61"}
assert case_keys("AT.37614") == {"37614"}
assert case_keys("37614", allow_bare=True) == {"37614"}
assert case_keys("IV/28") == {"28"} and case_keys("IV/28.812") == {"28812"}
assert published_pairs("97/404/EC") == {(1997, 404)}
assert published_pairs("2003/569/EC") == {(2003, 569)}
assert published_pairs("3855/91/ECSC") == {(1991, 3855)}
assert celex_pairs("31997D0404") == {(1997, 404)}
assert formal_pairs("C(2002) 5087 final") == {(2002, 5087)}
assert oj_reference_to_celex("82/301/EEC") == "31982D0301"

# Section 1: one check per kind of text the patterns are meant to handle.
def _levels(text: str) -> list[tuple[str, str, str, str]]:
    return [(h["reference_normalized"], h["reference_candidate"], h["reference_key"], h["reference_key_suffix"])
            for h in find_commission_references(text) if h["reference_type"] == "decision_case_number"]

assert _levels("Case IV/33.133-A (Soda-ash)") == [("IV/33.133-A", "IV/33.133-A", "33133", "33133-A")]
assert _levels("Case IV/33.133A") == [("IV/33.133-A", "IV/33.133-A", "33133", "33133-A")]
assert _levels("IV/33.133 \u2013 B: Soda-ash") == [("IV/33.133-B", "IV/33.133-B", "33133", "33133-B")]
assert _levels("COMP/E-3/34.117") == [("COMP/E-3/34.117", "COMP/34.117", "34117", "")]
assert _levels("!V | 33.133") == [("IV/33.133", "IV/33.133", "33133", "")]
assert _levels("IV / 33 . 133") == _levels("IV/33,133") == [("IV/33.133", "IV/33.133", "33133", "")]
assert _levels("Decision No IV/28·851-General Motors Continental") == [("IV/28.851", "IV/28.851", "28851", "")]
assert _levels("Case IV/31-741 Sandoz") == [("IV/31.741", "IV/31.741", "31741", "")]
assert _levels("IV/33/133-B: Soda ash") == [("IV/33.133-B", "IV/33.133-B", "33133", "33133-B")]
assert _levels("IV/37-614/F3, into") [0][1] == "IV/37.614"
assert _levels("COMP/F-2/36/693 – Volkswagen")[0][1:3] == ("COMP/36.693", "36693")
assert _levels("COMP 19/2004") == _levels("!V 31-741") == []
assert _levels("IV/F-1/36.756")[0][1:3] == ("IV/36.756", "36756")
assert _levels("IV/35.691/E-4: Pre-insulated pipes")[0][1] == "IV/35.691"
assert [c for _, c, _, _ in _levels("Cases IV/31.370 and 31.446")] == ["IV/31.370", "IV/31.446"]
assert _levels("in Case IV/33.133.") == [("IV/33.133", "IV/33.133", "33133", "")]
assert _levels("Case COMP/AT.39595 \u2013 A++")[0][1:] == ("AT.39595", "39595", "")
assert _levels("Case AT.39686 \u2013 Cephalon")[0][3] == ""
assert _levels("in Case COMP/33.133. 38 On 4 May")[0][1] == "COMP/33.133"
assert _levels("Annex IV.\n71 In the third place") == _levels("Appendices IV.24 and V.34") == []
assert _levels("priced at 12.500 EUR") == _levels("paragraphs 33 and 34") == _levels("COMP/M.1524") == []
assert _levels("ECDC/CA/IV/2010/RMU") == _levels("Case VII/AMA/IV/93") == []
assert [h["instrument"] for h in find_commission_references("Council Directive 2006/112/EC and Commission Decision 98/531/EC")] == ["directive", "decision"]
_instruments = lambda t: [h["instrument"] for h in find_commission_references(t) if h["reference_type"] == "decision_oj_reference"]
assert _instruments("zur Änderung der Richtlinie 82/891/EWG des Rates, der Richtlinien 2001/24/EG, 2002/47/EG, "
                    "2004/25/EG, 2005/56/EG, 2007/36/EG, 2011/35/EU, 2012/30/EU und 2013/36/EU sowie") == ["directive"] * 9
assert _instruments("Commission Decisions 98/1/EC and 98/2/EC") == ["decision", "decision"]
assert _instruments("Directive 2002/47/EC and Commission Decision 98/531/EC") == ["directive", "decision"]
assert _instruments("Decision 2001/462/EC (OJ 2001 L 162, p. 21), and 2001/463/EC") == ["decision", ""]
assert case_suffix_keys("IV/33.133-A") == case_suffix_keys("ex-33133A/CARBONATE") == {"33133-A"}
assert case_suffix_keys("AT.39686 \u2013 Cephalon") == set()

# Section 3: court case numbers.
_courts = lambda t: [h["reference_normalized"] for h in find_court_references(t)]
assert _courts("C-12/85") == _courts("C 12/85") == _courts("C.12/85") == ["C-12/85"]
assert _courts("T 201/04") == ["T-201/04"] and _courts("F.45-10") == ["F-45/10"]
assert _courts("Case C-123/21 P, para. 4") == ["C-123/21 P"] and _courts("T-55/19 P-DEP") == ["T-55/19 P-DEP"]
assert _courts("Case 12/85") == _courts("affaire 12/85") == _courts("Rechtssache 12/85") == ["12/85"]
assert _courts("Joined Cases 56/64 and 58/64") == ["56/64", "58/64"]
assert _courts("Joined Cases Nos. 6/64") == ["6/64"]
assert _courts("Cases C-22/10 and 23/10") == ["C-22/10", "C-23/10"]
assert _courts("Cases T-68/04, T-69/04 and T-73/04") == ["T-68/04", "T-69/04", "T-73/04"]
assert _courts("Regulation No 17/62") == _courts("on 12/85 pages") == _courts("C 12 85") == []
assert _courts("COMP/C-1/37.451") == _courts("1/2003") == []
assert [h["reference_type"] for h in find_court_references("Case 85/76 and Case T-41/96")] == list(COURT_REFERENCE_TYPES[::-1])
