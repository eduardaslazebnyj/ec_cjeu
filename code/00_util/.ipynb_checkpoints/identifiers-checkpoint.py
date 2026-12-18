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
  spacing; they aim at recall, so a later step must check the hits.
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
    "COMMISSION_CASE_SIMPLE_RE", "COMMISSION_CASE_SUBSERIES_RE",
    "DECISION_OJ_REFERENCE_RE", "CELEX_DECISION_RE", "REFERENCE_FAMILIES",
    "normalize_case_simple", "normalize_case_subseries",
    "normalize_oj_reference", "normalize_celex_match",
    "find_commission_references", "expand_year", "split_aliases",
    "case_keys", "published_pairs", "celex_pairs", "formal_pairs",
    "decision_keys", "keys_for_value", "oj_reference_to_celex",
    "normalize_celex", "complete_celex", "parse_court_case_number",
    "court_internal_key", "normalize_court_suffix", "docket_keys",
]

DASHES = "‐‑‒–—−"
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

# IV/61, IV/26.760, COMP/37.792, AT.39904. Spaces and line breaks are allowed
# around the separator and the dots, and one OCR break inside an undotted
# number ("IV/26 760"); normalisation removes them.
COMMISSION_CASE_SIMPLE_RE = re.compile(
    r"""
    (?<![A-Za-z0-9])
    (?P<prefix>COMP|IV|AT)
    \s*
    [./\-]
    \s*
    (?P<number>
        \d{1,2}\s*\.\s*\d{3,5}(?:\s*\.\s*\d+)?
        |
        \d{1,2}\s+\d{3,5}
        |
        \d{2,6}
    )
    (?![A-Za-z0-9.])
    """,
    re.IGNORECASE | re.VERBOSE,
)

# COMP sub-series: COMP/F-2/32432, COMP/F2/99912, COMP/E-1/36.756
COMMISSION_CASE_SUBSERIES_RE = re.compile(
    r"""
    (?<![A-Za-z0-9/])
    COMP
    \s*/\s*
    (?P<section>[A-Z](?:\s*[-‐‑‒–—−]\s*)?\d?)
    \s*/\s*
    (?P<number>\d{1,2}\s*\.\s*\d{3,5}|\d{2,6})
    (?![A-Za-z0-9]|\s*\.\s*\d)
    """,
    re.IGNORECASE | re.VERBOSE,
)

# Published decision references with a treaty suffix: 98/531/EC, 2003/706/EC.
DECISION_OJ_REFERENCE_RE = re.compile(
    r"""
    (?<![A-Za-z0-9])
    (?P<part1>\d{1,4})
    \s*/\s*
    (?P<part2>\d{1,4})
    \s*/\s*
    (?P<suffix>EEC|EC|EU|ECSC|EURATOM)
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

_COMMISSION_WORD_RE = re.compile(r"\bCommission\b", re.IGNORECASE)
_DECISION_WORD_RE = re.compile(r"\bDecision\b", re.IGNORECASE)


def normalize_case_simple(match: re.Match) -> str:
    """``IV / 26 .760`` -> ``IV/26.760``; ``at.39904`` -> ``AT.39904``."""
    prefix = match.group("prefix").upper()
    number = re.sub(r"\s+", "", match.group("number"))
    return f"AT.{number}" if prefix == "AT" else f"{prefix}/{number}"


def normalize_case_subseries(match: re.Match) -> str:
    """``COMP / f – 2 / 32432`` -> ``COMP/F-2/32432``."""
    section = _DASH_RE.sub("-", re.sub(r"\s+", "", match.group("section")).upper())
    number = re.sub(r"\s+", "", match.group("number"))
    return f"COMP/{section}/{number}"


def normalize_oj_reference(match: re.Match) -> str:
    """``98 / 531 / ec`` -> ``98/531/EC``."""
    return f"{match.group('part1')}/{match.group('part2')}/{match.group('suffix').upper()}"


def normalize_celex_match(match: re.Match) -> str:
    """``31998d0531`` -> ``31998D0531``."""
    return f"3{match.group('year')}D{match.group('number')}"


# (reference_type, pattern, normaliser), in the order 03_matching/01 scans them.
REFERENCE_FAMILIES = [
    ("decision_case_number", COMMISSION_CASE_SUBSERIES_RE, normalize_case_subseries),
    ("decision_case_number", COMMISSION_CASE_SIMPLE_RE, normalize_case_simple),
    ("decision_oj_reference", DECISION_OJ_REFERENCE_RE, normalize_oj_reference),
    ("decision_celex", CELEX_DECISION_RE, normalize_celex_match),
]


def find_commission_references(text: str, *, context_chars: int = 250) -> list[dict[str, Any]]:
    """Every candidate Commission reference in ``text``, one dict per hit.

    Keys: ``reference_type``, ``matched_text``, ``reference_normalized``,
    ``start_char``, ``end_char``, ``commission_nearby``, ``decision_nearby``,
    ``commission_and_decision_nearby`` (whether those words occur within
    ``context_chars`` of the hit) and ``context`` (that window, whitespace
    collapsed). Output is identical to ``scan_text`` in 03_matching/01.
    """
    hits: list[dict[str, Any]] = []
    for reference_type, pattern, normalizer in REFERENCE_FAMILIES:
        for match in pattern.finditer(text):
            left = max(0, match.start() - context_chars)
            right = min(len(text), match.end() + context_chars)
            context = text[left:right]
            commission = bool(_COMMISSION_WORD_RE.search(context))
            decision = bool(_DECISION_WORD_RE.search(context))
            hits.append({
                "reference_type": reference_type,
                "matched_text": match.group(0),
                "reference_normalized": normalizer(match),
                "start_char": int(match.start()),
                "end_char": int(match.end()),
                "commission_nearby": commission,
                "decision_nearby": decision,
                "commission_and_decision_nearby": commission and decision,
                "context": re.sub(r"\s+", " ", context).strip(),
            })
    return hits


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
    of type ``decision_case_number``), plus everything from ``decision_keys``.
    Same as ``keys_for_field`` in 03_matching/03.
    """
    out = decision_keys(value)
    if is_case_number:
        out.update(("case", key) for key in case_keys(value, allow_bare=True))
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
