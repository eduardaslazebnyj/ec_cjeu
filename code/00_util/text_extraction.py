"""
Turn downloaded documents (PDF, HTML, plain text) into clean UTF-8 text.

This is the procedure shared by 01_commission 02, 04, 07, 10 and
02_court 04. For a PDF it tries three extractors in order and keeps the
first result that passes the quality checks:

1. PyMuPDF (native text layer);
2. ``pdftotext -layout`` (Poppler), if installed;
3. MinerU OCR, if installed.

If none passes, the last non-empty result is kept with status ``review``
and the reasons it failed; if nothing produced text the status is
``failed``. HTML and plain text are decoded with the most plausible
encoding (fewest corrupted characters), HTML is reduced to its main
content element, and every text is cleaned with ``clean_document_text``.

Quality checks (``assess_text``), with the thresholds in ``ExtractionSettings``:

* ``too_little_text``      fewer than 200 characters;
* ``low_text_per_page``    a PDF with fewer than 500 characters per page;
* ``encoding_corruption``  3 or more signs of wrongly decoded text, such as
                           ``Ã©`` for ``é`` or ``â€™`` for ``’``;
* ``fragmented_text``      more than 20 % of words are a single letter.

The checks work for any alphabet (``check_rules="unicode"``, the default).
``check_rules="latin"`` restores the earlier rules, which counted every ``Ã``
and ``Â`` and treated Greek or Cyrillic text as fragmented. They are
heuristics that flag suspicious text; they do not measure how accurate an
extraction is.

Typical use::

    from text_extraction import extract_to_file
    result = extract_to_file(raw_path, text_path)   # writes text_path
    result["processing_status"], result["extraction_method"], result["text_sha256"]
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from table_io import sha256_file

try:  # PyMuPDF (new import name first; "fitz" is the deprecated alias)
    import pymupdf as fitz
except Exception:  # pragma: no cover - optional dependency
    try:
        import fitz
    except Exception:
        fitz = None

try:
    from bs4 import BeautifulSoup, UnicodeDammit
except Exception:  # pragma: no cover - optional dependency
    BeautifulSoup = None
    UnicodeDammit = None

try:
    from charset_normalizer import from_bytes as charset_from_bytes
except Exception:  # pragma: no cover - optional dependency
    charset_from_bytes = None

__all__ = [
    "ExtractionSettings", "DEFAULT_SETTINGS", "available_tools",
    "normalize_unicode", "clean_document_text", "markdown_to_plain_text",
    "count_bad_encoding_markers", "one_char_token_ratio", "decode_issue_count",
    "assess_text", "decode_bytes", "extract_text_from_html",
    "extract_text_from_plain", "extract_pdf_pymupdf", "extract_pdf_pdftotext",
    "extract_pdf_mineru", "pdf_page_count", "extract_pdf", "extract_non_pdf",
    "extract_document", "extract_to_file",
]

HTML_FORMATS = {"html", "htm", "xhtml", "xml"}
PLAIN_FORMATS = {"txt", "text"}


@dataclass(frozen=True)
class ExtractionSettings:
    """Thresholds and switches. The defaults are the values every notebook used."""

    min_total_chars: int = 200
    min_pdf_chars_per_page: int = 500
    max_bad_encoding_markers: int = 3
    max_one_char_token_ratio: float = 0.20
    bad_encoding_markers: tuple[str, ...] = ("\ufffd", "Ã", "Â", "â€™", "â€œ", "â€", "ðŸ")

    # "unicode": encoding check counts only byte sequences that arise when UTF-8
    # is read as Windows-1252 (e.g. "Ã©", "â€™"), and the fragmentation check
    # counts words in any alphabet. "latin": the earlier rules, which also count
    # every "Ã"/"Â" (valid letters in Portuguese and French) and see Greek or
    # Cyrillic text as fully fragmented.
    check_rules: str = "unicode"

    run_pdftotext: bool = True
    run_ocr: bool = True
    pdftotext_timeout_seconds: int = 300
    ocr_timeout_seconds: int = 900  # MinerU time limit (the minimum when scaled by pages)

    # MinerU options. None keeps MinerU's own default.
    mineru_backend: str | None = None       # e.g. "pipeline"
    mineru_method: str | None = None        # e.g. "ocr"
    ocr_seconds_per_page: float | None = None  # scale the time limit with page count
    ocr_timeout_cap_seconds: int | None = None  # upper bound for the scaled limit
    mineru_environment: tuple[tuple[str, str], ...] = ()  # extra environment variables
    # MinerU writes Markdown. True strips its markup (headings, bold, links) and
    # keeps the wording; False keeps the Markdown as written.
    mineru_strip_markdown: bool = True

    supported_formats: frozenset[str] = frozenset({"pdf", *HTML_FORMATS, *PLAIN_FORMATS})

    # Removed from HTML before choosing the main content element.
    html_remove_selectors: tuple[str, ...] = (
        "script", "style", "noscript", "nav", "footer", "header", "form", "aside",
        "[class*='cookie']", "[id*='cookie']", "[class*='share']",
        "[class*='language']", "[aria-label*='language']",
        "[class*='pagination']", "[class*='print']",
    )
    # Candidate main-content elements; the one with the most text (>= 100
    # characters) is used, otherwise the whole document.
    html_candidate_selectors: tuple[str, ...] = (
        "main", "article", "#document1", "#TexteOnly", "#text",
        ".document-content", ".document", ".content", "body",
    )

    pdftotext_cli: str | None = field(default_factory=lambda: shutil.which("pdftotext"))
    mineru_cli: str | None = field(
        default_factory=lambda: shutil.which("mineru") or shutil.which("magic-pdf")
    )


DEFAULT_SETTINGS = ExtractionSettings()


def available_tools(settings: ExtractionSettings = DEFAULT_SETTINGS) -> dict[str, bool]:
    """Which extractors this machine can run."""
    return {
        "pymupdf": fitz is not None,
        "pdftotext": settings.pdftotext_cli is not None,
        "mineru": settings.mineru_cli is not None,
        "beautifulsoup": BeautifulSoup is not None,
        "charset_normalizer": charset_from_bytes is not None,
    }


# --------------------------------------------------------------------------
# Text cleaning
# --------------------------------------------------------------------------

_UNICODE_REPLACEMENTS = {
    "\u00a0": " ",   # no-break space
    "\u200b": "",    # zero-width space
    "\ufeff": "",    # byte-order mark
    "\r\n": "\n",
    "\r": "\n",
    "\f": "\n\n",    # page break
}

_LETTERS = "A-Za-zÀ-ÖØ-öø-ÿ"


def normalize_unicode(text: str) -> str:
    """NFKC-normalise and unify line breaks and invisible spaces."""
    text = unicodedata.normalize("NFKC", text or "")
    for old, new in _UNICODE_REPLACEMENTS.items():
        text = text.replace(old, new)
    return text


def clean_document_text(text: str) -> str:
    """Light cleaning that keeps the document's paragraphs readable.

    Removes soft hyphens, re-joins words split by a hyphen at a line end,
    collapses runs of spaces, trims spaces around line breaks and allows at
    most one empty line in a row. Returns ``""`` or text ending in ``\\n``.
    """
    text = normalize_unicode(text)
    text = text.replace("\u00ad", "")
    text = re.sub(rf"(?<=[{_LETTERS}])[-‐‑]\s*\n\s*(?=[a-zà-öø-ÿ])", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n" if text.strip() else ""


def markdown_to_plain_text(text: str) -> str:
    """Strip common Markdown markup from MinerU output, keeping all wording."""
    text = text or ""
    text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", text)          # images -> alt text
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)           # links -> link text
    text = re.sub(r"(?m)^\s{0,3}#{1,6}\s+", "", text)              # headings
    text = re.sub(r"(?m)^\s{0,3}>\s?", "", text)                   # block quotes
    text = re.sub(r"(?m)^\s*```[A-Za-z0-9_-]*\s*$", "", text)      # code fences
    text = re.sub(r"(?m)^\s*(?:---+|\*\*\*+|___+)\s*$", "", text)  # horizontal rules
    return text.replace("**", "").replace("__", "").replace("`", "")


# --------------------------------------------------------------------------
# Quality checks
# --------------------------------------------------------------------------

# Characters that the second byte of a UTF-8 letter becomes when the text is
# decoded as Windows-1252: U+00A0-U+00BF and the Windows-1252 extras.
_CP1252_TRAIL = "".join(chr(c) for c in range(0xA0, 0xC0)) + "€‚ƒ„…†‡ˆ‰Š‹ŒŽ‘’“”•–—˜™š›œžŸ"


def _mojibake_pattern() -> re.Pattern:
    # Text is NFKC-normalised before it is checked, which rewrites some of
    # these characters ("¼" -> "1⁄4", "¨" -> " ̈"), so their normalised forms
    # are matched too. Forms that are a plain space or a single letter or
    # digit are left out, as those also follow "Ã"/"Â" in correct text.
    forms = set(_CP1252_TRAIL) | {unicodedata.normalize("NFKC", c) for c in _CP1252_TRAIL}
    forms = {f for f in forms if not (len(f) == 1 and (f.isspace() or f.isalnum()))}
    alternatives = "|".join(re.escape(f) for f in sorted(forms, key=len, reverse=True))
    # "Ã©" (é), "Â°" (°), "â€" (start of ’ “ ” – …), replacement character, "ðŸ" (emoji).
    return re.compile(f"[ÂÃ](?:{alternatives})|â€|\ufffd|ðŸ")


_MOJIBAKE_RE = _mojibake_pattern()
_LATIN_WORD_RE = re.compile(rf"[{_LETTERS}]+")
_ANY_WORD_RE = re.compile(r"[^\W\d_]+")  # letters of any alphabet


def count_bad_encoding_markers(text: str, settings: ExtractionSettings = DEFAULT_SETTINGS) -> int:
    """Number of signs of wrongly decoded text (mojibake)."""
    text = text or ""
    if settings.check_rules == "latin":
        return sum(text.count(marker) for marker in settings.bad_encoding_markers)
    return len(_MOJIBAKE_RE.findall(text))


def one_char_token_ratio(text: str, settings: ExtractionSettings = DEFAULT_SETTINGS) -> float:
    """Share of words that are one letter long (1.0 if there are no words).

    A high share means the extractor split words into letters.
    """
    pattern = _LATIN_WORD_RE if settings.check_rules == "latin" else _ANY_WORD_RE
    tokens = pattern.findall(text or "")
    if not tokens:
        return 1.0
    return sum(len(token) == 1 for token in tokens) / len(tokens)


def decode_issue_count(text: str, settings: ExtractionSettings = DEFAULT_SETTINGS) -> int:
    """Mojibake markers plus control characters; used to rank decodings.

    Always uses the original marker list, so the choice of encoding does not
    depend on ``check_rules``.
    """
    control = sum(
        1 for char in text if unicodedata.category(char).startswith("C") and char not in "\n\t"
    )
    return sum(text.count(marker) for marker in settings.bad_encoding_markers) + control


def assess_text(
    text: str,
    *,
    file_format: str,
    n_pages: int | None,
    settings: ExtractionSettings = DEFAULT_SETTINGS,
) -> dict[str, Any]:
    """Run the quality checks. ``passes`` is True when ``reasons`` is empty."""
    text = text or ""
    n_chars = len(text)
    bad_markers = count_bad_encoding_markers(text, settings)
    fragment_ratio = one_char_token_ratio(text, settings)
    chars_per_page = n_chars / n_pages if file_format == "pdf" and n_pages else None

    reasons: list[str] = []
    if n_chars < settings.min_total_chars:
        reasons.append("too_little_text")
    if chars_per_page is not None and chars_per_page < settings.min_pdf_chars_per_page:
        reasons.append("low_text_per_page")
    if bad_markers >= settings.max_bad_encoding_markers:
        reasons.append("encoding_corruption")
    if fragment_ratio > settings.max_one_char_token_ratio:
        reasons.append("fragmented_text")

    return {
        "passes": not reasons,
        "reasons": reasons,
        "n_chars": n_chars,
        "n_pages": n_pages,
        "chars_per_page": round(chars_per_page, 1) if chars_per_page is not None else None,
        "bad_encoding_markers": bad_markers,
        "one_char_token_ratio": round(fragment_ratio, 4),
    }


# --------------------------------------------------------------------------
# Decoding HTML and plain text
# --------------------------------------------------------------------------

def _declared_html_encoding(data: bytes) -> str | None:
    head = data[:8192].decode("ascii", errors="ignore")
    for pattern in (
        r'<meta[^>]+charset\s*=\s*["\']?\s*([A-Za-z0-9._-]+)',
        r'<meta[^>]+content\s*=\s*["\'][^"\']*charset\s*=\s*([A-Za-z0-9._-]+)',
        r'<\?xml[^>]+encoding\s*=\s*["\']([^"\']+)',
    ):
        match = re.search(pattern, head, flags=re.I)
        if match:
            return match.group(1).strip()
    return None


def decode_bytes(
    data: bytes,
    *,
    is_html: bool = False,
    settings: ExtractionSettings = DEFAULT_SETTINGS,
) -> tuple[str, dict[str, Any]]:
    """Decode bytes with the most plausible encoding.

    Candidates, in order: byte-order mark, the charset an HTML page declares,
    strict UTF-8, BeautifulSoup's guess (HTML), charset-normalizer's top
    three, cp1252, latin-1. The candidate with the fewest corrupted or
    control characters wins; earlier candidates win ties. Returns the text
    and ``{"encoding", "encoding_source"}``.
    """
    candidates: list[tuple[str, str, str]] = []

    if data.startswith(b"\xef\xbb\xbf"):
        candidates.append(("utf-8-sig", "bom", data.decode("utf-8-sig", errors="replace")))
    elif data.startswith((b"\xff\xfe", b"\xfe\xff")):
        candidates.append(("utf-16", "bom", data.decode("utf-16", errors="replace")))

    declared = _declared_html_encoding(data) if is_html else None
    if declared:
        try:
            candidates.append((declared, "declared", data.decode(declared, errors="replace")))
        except (LookupError, UnicodeError):
            pass

    try:
        candidates.append(("utf-8", "strict_utf8", data.decode("utf-8", errors="strict")))
    except UnicodeDecodeError:
        pass

    if is_html and UnicodeDammit is not None:
        try:
            dammit = UnicodeDammit(data, is_html=True, smart_quotes_to=None)
            if dammit.unicode_markup:
                candidates.append(
                    (dammit.original_encoding or "unknown", "unicode_dammit", dammit.unicode_markup)
                )
        except Exception:
            pass

    if charset_from_bytes is not None:
        try:
            for match in list(charset_from_bytes(data))[:3]:
                candidates.append(
                    (getattr(match, "encoding", None) or "unknown", "charset_normalizer", str(match))
                )
        except Exception:
            pass

    for encoding in ("cp1252", "latin-1"):
        candidates.append((encoding, "fallback", data.decode(encoding, errors="replace")))

    unique: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for encoding, source, text in candidates:
        digest = hashlib.sha1(text.encode("utf-8", errors="ignore")).hexdigest()
        if digest not in seen:
            seen.add(digest)
            unique.append((encoding, source, text))

    encoding, source, text = min(unique, key=lambda item: decode_issue_count(item[2], settings))
    return normalize_unicode(text), {"encoding": encoding, "encoding_source": source}


def extract_text_from_html(
    path: Path, settings: ExtractionSettings = DEFAULT_SETTINGS
) -> tuple[str, dict[str, Any]]:
    """Main text of an HTML file, plus which element was used and the encoding."""
    if BeautifulSoup is None:
        raise RuntimeError("BeautifulSoup (beautifulsoup4) is not installed.")

    html, decode_meta = decode_bytes(Path(path).read_bytes(), is_html=True, settings=settings)
    soup = BeautifulSoup(html, "html.parser")

    for selector in settings.html_remove_selectors:
        try:
            for tag in soup.select(selector):
                tag.decompose()
        except Exception:
            pass

    candidates: list[tuple[int, str, str]] = []
    for selector in settings.html_candidate_selectors:
        try:
            for tag in soup.select(selector):
                text = tag.get_text("\n", strip=True)
                if len(text) >= 100:
                    candidates.append((len(text), selector, text))
        except Exception:
            pass

    if candidates:
        _, selected, text = max(candidates, key=lambda item: item[0])
    else:
        selected, text = "document", soup.get_text("\n", strip=True)

    return clean_document_text(text), {
        "method": "html", "n_pages": None, "html_selected_container": selected, **decode_meta,
    }


def extract_text_from_plain(
    path: Path, settings: ExtractionSettings = DEFAULT_SETTINGS
) -> tuple[str, dict[str, Any]]:
    """Text of a plain-text file, decoded with ``decode_bytes``."""
    text, decode_meta = decode_bytes(Path(path).read_bytes(), is_html=False, settings=settings)
    return clean_document_text(text), {"method": "plain_text", "n_pages": None, **decode_meta}


# --------------------------------------------------------------------------
# PDF extractors: each returns (clean text, number of pages or None)
# --------------------------------------------------------------------------

def pdf_page_count(path: Path) -> int | None:
    """Number of pages, or None if PyMuPDF is missing or cannot open the file."""
    if fitz is None:
        return None
    try:
        with fitz.open(path) as document:
            return len(document)
    except Exception:
        return None


def extract_pdf_pymupdf(path: Path, settings: ExtractionSettings = DEFAULT_SETTINGS) -> tuple[str, int | None]:
    """Native text layer via PyMuPDF, page by page in reading order."""
    if fitz is None:
        raise RuntimeError("PyMuPDF is not installed.")
    with fitz.open(path) as document:
        pages = [page.get_text("text", sort=True) or "" for page in document]
        n_pages = len(document)
    return clean_document_text("\n\n".join(pages)), n_pages


def extract_pdf_pdftotext(path: Path, settings: ExtractionSettings = DEFAULT_SETTINGS) -> tuple[str, int | None]:
    """Native text layer via Poppler's ``pdftotext -layout -enc UTF-8``."""
    if settings.pdftotext_cli is None:
        raise RuntimeError("pdftotext is not available on PATH.")
    with tempfile.TemporaryDirectory(prefix="pdftotext_") as tmpdir:
        output_path = Path(tmpdir) / "output.txt"
        completed = subprocess.run(
            [settings.pdftotext_cli, "-layout", "-enc", "UTF-8", str(path), str(output_path)],
            capture_output=True, text=True, timeout=settings.pdftotext_timeout_seconds, check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(completed.stderr[-2000:] or "pdftotext failed")
        text = output_path.read_text(encoding="utf-8", errors="replace")
    return clean_document_text(text), pdf_page_count(path)


def _mineru_timeout(input_pdf: Path, settings: ExtractionSettings) -> tuple[int, int | None]:
    n_pages = pdf_page_count(input_pdf)
    timeout = settings.ocr_timeout_seconds
    if settings.ocr_seconds_per_page and n_pages:
        timeout = max(timeout, int(n_pages * settings.ocr_seconds_per_page))
        if settings.ocr_timeout_cap_seconds:
            timeout = min(timeout, settings.ocr_timeout_cap_seconds)
    return timeout, n_pages


def _run_mineru(input_pdf: Path, output_dir: Path, settings: ExtractionSettings) -> None:
    if settings.mineru_cli is None:
        raise RuntimeError("MinerU is not available on PATH.")
    command = [settings.mineru_cli, "-p", str(input_pdf), "-o", str(output_dir)]
    if settings.mineru_backend:
        command += ["-b", settings.mineru_backend]
    if settings.mineru_method:
        command += ["-m", settings.mineru_method]
    environment = os.environ.copy()
    environment.setdefault("ORT_LOG_SEVERITY_LEVEL", "3")
    environment.update(dict(settings.mineru_environment))
    timeout, n_pages = _mineru_timeout(input_pdf, settings)
    pages = n_pages if n_pages is not None else "unknown"
    try:
        completed = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout,
            env=environment, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"MinerU timed out after {timeout} seconds for a {pages}-page PDF.") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or "")[-4000:].strip() or (completed.stdout or "")[-2000:].strip()
        raise RuntimeError(
            f"MinerU failed with return code {completed.returncode}. Pages: {pages}. "
            f"Timeout allowance: {timeout}s. Output tail: {detail or 'none'}"
        )


def _largest_mineru_output(output_dir: Path) -> tuple[Path | None, bool]:
    """Largest non-empty Markdown file MinerU wrote, else the largest .txt.
    The boolean says whether the file is Markdown."""
    for pattern, is_markdown in (("**/*.md", True), ("**/*.txt", False)):
        files = [p for p in output_dir.glob(pattern) if p.is_file() and p.stat().st_size > 0]
        if files:
            return max(files, key=lambda p: p.stat().st_size), is_markdown
    return None, False


def extract_pdf_mineru(path: Path, settings: ExtractionSettings = DEFAULT_SETTINGS) -> tuple[str, int | None]:
    """OCR via MinerU; its Markdown output is converted to plain text."""
    with tempfile.TemporaryDirectory(prefix="mineru_") as tmpdir:
        output_dir = Path(tmpdir)
        _run_mineru(path, output_dir, settings)
        found, is_markdown = _largest_mineru_output(output_dir)
        if found is None:
            raise RuntimeError("MinerU completed but produced no non-empty text.")
        text = found.read_text(encoding="utf-8", errors="replace")
        if is_markdown and settings.mineru_strip_markdown:
            text = markdown_to_plain_text(text)
    return clean_document_text(text), pdf_page_count(path)


# --------------------------------------------------------------------------
# The fallback ladder
# --------------------------------------------------------------------------

def _try(path: Path, method: str, extractor: Callable, settings: ExtractionSettings):
    try:
        text, n_pages = extractor(path, settings)
    except Exception as exc:
        return None, repr(exc)
    assessment = assess_text(text, file_format="pdf", n_pages=n_pages, settings=settings)
    return {"method": method, "text": text, "assessment": assessment}, ""


def _result(selected, status, review_reason, ocr_used, fallback_reason, errors):
    return {
        "selected": selected, "status": status, "review_reason": review_reason,
        "ocr_used": ocr_used, "fallback_reason": "; ".join(fallback_reason), "errors": errors,
    }


def extract_pdf(path: Path, settings: ExtractionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """PyMuPDF, then pdftotext, then MinerU OCR; first result that passes wins.

    Returns ``selected`` (``{"method", "text", "assessment"}`` or None),
    ``status`` (success / review / failed), ``review_reason``, ``ocr_used``,
    ``fallback_reason`` (why earlier steps were not kept) and ``errors``.
    Method names: ``pymupdf``, ``pdftotext``, ``mineru_ocr``.
    """
    attempts: list[dict[str, Any]] = []
    errors: list[str] = []
    fallback: list[str] = []

    # 1. Native text layer: PyMuPDF.
    attempt, error = _try(path, "pymupdf", extract_pdf_pymupdf, settings)
    if error:
        errors.append(f"pymupdf: {error}")
        fallback.append("pymupdf_failed")
    elif attempt is not None:
        attempts.append(attempt)
        if attempt["assessment"]["passes"]:
            return _result(attempt, "success", "", False, fallback, errors)
        fallback.extend(f"pymupdf:{r}" for r in attempt["assessment"]["reasons"])

    # 2. Native fallback: pdftotext -layout.
    if settings.run_pdftotext and settings.pdftotext_cli is not None:
        attempt, error = _try(path, "pdftotext", extract_pdf_pdftotext, settings)
        if error:
            errors.append(f"pdftotext: {error}")
            fallback.append("pdftotext_failed")
        elif attempt is not None:
            attempts.append(attempt)
            if attempt["assessment"]["passes"]:
                return _result(attempt, "success", "", False, fallback, errors)
            fallback.extend(f"pdftotext:{r}" for r in attempt["assessment"]["reasons"])
    elif settings.run_pdftotext:
        fallback.append("pdftotext_unavailable")

    # 3. OCR fallback: MinerU. Its text is kept even if it fails the checks.
    if settings.run_ocr and settings.mineru_cli is not None:
        attempt, error = _try(path, "mineru_ocr", extract_pdf_mineru, settings)
        if error:
            errors.append(f"mineru_ocr: {error}")
            fallback.append("mineru_failed")
        elif attempt is not None and attempt["text"].strip():
            attempts.append(attempt)
            if attempt["assessment"]["passes"]:
                return _result(attempt, "success", "", True, fallback, errors)
            review = "; ".join(f"mineru:{r}" for r in attempt["assessment"]["reasons"])
            return _result(attempt, "review", review, True, fallback, errors)
    elif settings.run_ocr:
        fallback.append("mineru_unavailable")

    # Nothing passed: keep the latest non-empty result for review.
    nonempty = [a for a in attempts if a.get("text", "").strip()]
    if nonempty:
        selected = nonempty[-1]
        review = "; ".join(f"{selected['method']}:{r}" for r in selected["assessment"]["reasons"])
        return _result(
            selected, "review", review or "no_method_passed_checks",
            selected["method"] == "mineru_ocr", fallback, errors,
        )
    return _result(None, "failed", "no_text_extracted", False, fallback, errors)


def extract_non_pdf(
    path: Path, file_format: str, settings: ExtractionSettings = DEFAULT_SETTINGS
) -> dict[str, Any]:
    """HTML or plain text, returned in the same shape as ``extract_pdf``."""
    extractor = extract_text_from_html if file_format in HTML_FORMATS else extract_text_from_plain
    try:
        text, meta = extractor(path, settings)
        assessment = assess_text(text, file_format=file_format, n_pages=None, settings=settings)
    except Exception as exc:
        return _result(None, "failed", "extraction_failed", False, [], [repr(exc)])

    if not text.strip():
        return _result(None, "failed", "no_text_extracted", False, [], [])
    selected = {"method": meta["method"], "text": text, "assessment": assessment, "meta": meta}
    if assessment["passes"]:
        return _result(selected, "success", "", False, [], [])
    return _result(selected, "review", "; ".join(assessment["reasons"]), False, [], [])


def extract_document(
    path: Path | str,
    file_format: str | None = None,
    settings: ExtractionSettings = DEFAULT_SETTINGS,
) -> dict[str, Any]:
    """Extract text from one file. ``file_format`` defaults to the file suffix."""
    path = Path(path)
    file_format = (file_format or path.suffix.lstrip(".")).strip().lower()
    if file_format not in settings.supported_formats:
        return _result(None, "failed", "unsupported_file_format", False, [],
                       [f"unsupported_file_format:{file_format}"])
    if file_format == "pdf":
        return extract_pdf(path, settings)
    return extract_non_pdf(path, file_format, settings)


def extract_to_file(
    raw_path: Path | str,
    text_path: Path | str,
    file_format: str | None = None,
    settings: ExtractionSettings = DEFAULT_SETTINGS,
) -> dict[str, Any]:
    """Extract text from ``raw_path`` and write it to ``text_path``.

    Returns a flat record for the manifest or the JSONL state:
    ``processing_status``, ``extraction_method``, ``ocr_used``,
    ``fallback_reason``, ``review_reason``, ``text_path`` (absolute Path or
    None), ``text_sha256``, ``n_pages``, ``n_chars``, ``chars_per_page``,
    ``error``. Nothing is written when extraction failed. Rename the keys to
    the notebook's column names (e.g. ``clean_file_path``, ``clean_sha256``).
    """
    raw_path, text_path = Path(raw_path), Path(text_path)
    result = extract_document(raw_path, file_format, settings)
    selected = result["selected"]
    errors = " | ".join(result.get("errors", []))

    if selected is None:
        return {
            "processing_status": "failed", "extraction_method": "", "ocr_used": False,
            "fallback_reason": result.get("fallback_reason", ""),
            "review_reason": result.get("review_reason", "no_text_extracted"),
            "text_path": None, "text_sha256": "", "n_pages": None, "n_chars": 0,
            "chars_per_page": None, "error": errors or "no_text_extracted",
        }

    text_path.parent.mkdir(parents=True, exist_ok=True)
    text_path.write_text(selected["text"], encoding="utf-8")
    assessment = selected["assessment"]
    return {
        "processing_status": result["status"],
        "extraction_method": selected["method"],
        "ocr_used": bool(result["ocr_used"]),
        "fallback_reason": result.get("fallback_reason", ""),
        "review_reason": result.get("review_reason", ""),
        "text_path": text_path,
        "text_sha256": sha256_file(text_path),
        "n_pages": assessment.get("n_pages"),
        "n_chars": assessment.get("n_chars", len(selected["text"])),
        "chars_per_page": assessment.get("chars_per_page"),
        "error": errors,
    }
