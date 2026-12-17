"""
Downloading pages and files politely and reproducibly.

Shared by the download notebooks (01_commission 01, 03, 06, 09 and
02_court 01-03). Site-specific logic (which URLs to try, how to recognise a
valid decision document, the Playwright route for EUR-Lex) stays in the
notebooks; this module covers the session, the pause between requests and
saving one file with its checksum.
"""

from __future__ import annotations

import random
import time
from pathlib import Path
from typing import Any, Iterable

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from table_io import sha256_file, utc_now_iso

__all__ = ["DEFAULT_USER_AGENT", "make_session", "polite_sleep", "download_file"]

# Identifies the project to the servers it downloads from.
DEFAULT_USER_AGENT = "Mozilla/5.0 (compatible; ZHAW-EU-Antitrust-Research/1.0)"

DEFAULT_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/pdf;q=0.8,*/*;q=0.7",
    "Accept-Language": "en-US,en;q=0.9",
}


def make_session(
    user_agent: str = DEFAULT_USER_AGENT,
    *,
    extra_headers: dict[str, str] | None = None,
    retries: int = 0,
    backoff_seconds: float = 2.0,
) -> requests.Session:
    """A ``requests.Session`` with the project's headers.

    ``retries`` > 0 retries GET requests that fail with 429 or 5xx, waiting
    ``backoff_seconds``, then twice as long, and so on, and respecting the
    server's Retry-After header. The default 0 matches the notebooks, which
    handle failures themselves.
    """
    session = requests.Session()
    session.headers.update({"User-Agent": user_agent, **DEFAULT_HEADERS, **(extra_headers or {})})
    if retries > 0:
        retry = Retry(
            total=retries, backoff_factor=backoff_seconds,
            status_forcelist=(429, 500, 502, 503, 504), allowed_methods=("GET", "HEAD"),
            respect_retry_after_header=True,
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
    return session


def polite_sleep(base_seconds: float, jitter_seconds: float = 0.0) -> float:
    """Pause ``base_seconds`` plus a random 0-``jitter_seconds``; returns the pause."""
    delay = max(0.0, float(base_seconds)) + random.uniform(0, max(0.0, float(jitter_seconds)))
    if delay > 0:
        time.sleep(delay)
    return delay


def download_file(
    session: requests.Session,
    url: str,
    destination: Path | str,
    *,
    timeout_seconds: float = 120,
    min_bytes: int = 1,
    accepted_content_types: Iterable[str] | None = None,
    overwrite: bool = False,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Download one URL to ``destination`` and describe the result.

    The file is written to ``<destination>.part`` and renamed only when the
    download is complete and passes the checks, so a broken download never
    looks like a finished file. An existing file is kept unless ``overwrite``.

    Checks: HTTP status below 400, at least ``min_bytes`` bytes and, if
    ``accepted_content_types`` is given, a Content-Type starting with one of
    them (e.g. ``("application/pdf", "text/html")``).

    Returns ``status`` (``downloaded``, ``already_present`` or
    ``failed:<reason>``), ``url``, ``final_url``, ``http_status``,
    ``content_type``, ``bytes``, ``sha256``, ``path``, ``downloaded_at``,
    ``error``.
    """
    destination = Path(destination)
    record: dict[str, Any] = {
        "url": url, "final_url": "", "http_status": None, "content_type": "",
        "bytes": 0, "sha256": "", "path": destination, "downloaded_at": utc_now_iso(),
        "error": "",
    }

    if destination.exists() and destination.stat().st_size >= min_bytes and not overwrite:
        return {**record, "status": "already_present", "bytes": destination.stat().st_size,
                "sha256": sha256_file(destination)}

    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".part")
    try:
        with session.get(url, timeout=timeout_seconds, stream=True, headers=headers) as response:
            record.update(
                final_url=response.url, http_status=response.status_code,
                content_type=response.headers.get("Content-Type", ""),
            )
            if response.status_code >= 400:
                return {**record, "status": f"failed:http_{response.status_code}"}
            if accepted_content_types is not None:
                content_type = record["content_type"].split(";")[0].strip().lower()
                if not any(content_type.startswith(t.lower()) for t in accepted_content_types):
                    return {**record, "status": "failed:content_type"}
            with partial.open("wb") as handle:
                for chunk in response.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        handle.write(chunk)
    except requests.RequestException as exc:
        partial.unlink(missing_ok=True)
        return {**record, "status": "failed:request_error", "error": f"{type(exc).__name__}: {exc}"}

    size = partial.stat().st_size
    if size < min_bytes:
        partial.unlink(missing_ok=True)
        return {**record, "status": "failed:too_small", "bytes": size}

    partial.replace(destination)
    return {**record, "status": "downloaded", "bytes": size, "sha256": sha256_file(destination)}
