"""
Folder layout of the ec_cjeu repository, and helpers for paths inside it.

    ec_cjeu/                        PROJECT_ROOT  final, released files sit here
    ├── README.md, LICENSE, .gitignore
    ├── code/                       CODE
    │   ├── 00_util/                UTIL          shared helpers (this folder)
    │   ├── 01_commission/                        Commission decisions
    │   ├── 02_court/                             InfoCuria proceedings and documents
    │   ├── 03_matching/                          Court -> Commission links
    │   ├── 04_analysis/                          figures for the paper
    │   └── 05_citation_network/                  citations among court cases and decisions
    ├── input/                      INPUT         hand-made or external inputs, read only
    ├── data/                       DATA          (gitignored) large files
    │   ├── raw/<source>/           RAW           downloads as retrieved
    │   └── processed/<source>/     PROCESSED     extracted text (text/, markdown/)
    ├── logs/<source>/              LOGS          (gitignored) JSONL checkpoints, run info
    ├── output/<source>/            OUTPUT        tables produced by the pipeline
    └── analysis/                   ANALYSIS      manual analyses of the data

Every pipeline stage works on one *source* and uses the same four folders
for it: ``data/raw/<source>``, ``data/processed/<source>``,
``logs/<source>`` and ``output/<source>``. The sources are listed in
``SOURCES``; ``source_dirs(name)`` returns the four folders for one of them,
and the module-level constants (``COM_LEGACY``, ``COURT_INFOCURIA``, ...)
are ready-made shortcuts::

    from paths import COURT_INFOCURIA, INPUT
    COURT_INFOCURIA.output / "court_cases.xlsx"
    COURT_INFOCURIA.processed / "text"
    COURT_INFOCURIA.ensure()          # create the folders before writing

Root detection
--------------
The project root is the folder two levels above this file
(``code/00_util/paths.py`` -> ``ec_cjeu``), so it does not depend on the
folder Jupyter was started from. Setting the environment variable
``ECCJEU_PROJECT_ROOT`` overrides it, for example when the code and the data
live in different places on a server. Either way the root must contain
``code/``, ``input/`` and ``output/``; otherwise an error says what is missing.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import unquote

__all__ = [
    "PROJECT_ROOT", "CODE", "UTIL", "INPUT", "DATA", "RAW", "PROCESSED",
    "LOGS", "OUTPUT", "ANALYSIS", "SOURCES", "SourceDirs", "source_dirs",
    "COM_LEGACY", "COM_DBCOMP", "COM_REGISTRY", "COM_MANUAL", "FINAL_MANIFEST",
    "COURT_INFOCURIA", "COURT_REGEX", "CITATION_NETWORK", "find_project_root", "repo_path",
    "resolve_repo_path", "safe_filename", "text_path_for", "describe_layout",
]

ROOT_ENV_VAR = "ECCJEU_PROJECT_ROOT"

# Folders that must exist in the project root.
REQUIRED_ROOT_FOLDERS = ("code", "input", "output")

# Names the repository folder has had on different machines. Used only to
# repair absolute paths stored in old tables (see resolve_repo_path).
REPOSITORY_FOLDER_NAMES = ("ec_cjeu", "eccjeu")

# One entry per pipeline stage that owns raw/processed/logs/output folders.
SOURCES = {
    "com_legacy": "Historical DG COMP decision pages, 1964-2000 (01_commission 04-05)",
    "com_dbcomp": "DB-COMP decisions (01_commission 06-08)",
    "com_registry": "Commission antitrust case registry, case-data-AT.json (01_commission 01-03)",
    "com_manual": "Manually added Commission decisions (01_commission 09-10)",
    "final_manifest": "Combined Commission manifest (01_commission 11-14)",
    "court_infocuria": "InfoCuria proceedings and documents (02_court 01-04)",
    "court_regex": "Commission references in Court documents (03_matching 01-04)",
    "citation_network": "Citations among court cases and Commission decisions (05_citation_network 01-06)",
}


def find_project_root() -> Path:
    """Return the ec_cjeu folder, checked against the expected layout."""
    override = os.environ.get(ROOT_ENV_VAR, "").strip()
    if override:
        root = Path(override).expanduser().resolve()
        origin = f"{ROOT_ENV_VAR}={override}"
    else:
        root = Path(__file__).resolve().parents[2]
        origin = f"two folders above {Path(__file__).resolve()}"

    missing = [name for name in REQUIRED_ROOT_FOLDERS if not (root / name).is_dir()]
    if missing:
        raise FileNotFoundError(
            f"{root} (from {origin}) is not the ec_cjeu project root: it has no "
            f"{', '.join(name + '/' for name in missing)} folder. The root must "
            f"contain {', '.join(n + '/' for n in REQUIRED_ROOT_FOLDERS)}. Keep this "
            f"file in code/00_util/ or set {ROOT_ENV_VAR} to the project folder."
        )
    return root


PROJECT_ROOT = find_project_root()

CODE = PROJECT_ROOT / "code"
UTIL = CODE / "00_util"
INPUT = PROJECT_ROOT / "input"
DATA = PROJECT_ROOT / "data"
RAW = DATA / "raw"
PROCESSED = DATA / "processed"
LOGS = PROJECT_ROOT / "logs"
OUTPUT = PROJECT_ROOT / "output"
ANALYSIS = PROJECT_ROOT / "analysis"


class SourceDirs(NamedTuple):
    """The four folders one pipeline source uses."""

    name: str
    raw: Path        # data/raw/<source>
    processed: Path  # data/processed/<source>
    logs: Path       # logs/<source>
    output: Path     # output/<source>

    def ensure(self) -> "SourceDirs":
        """Create the four folders if they do not exist yet; return self."""
        for folder in (self.raw, self.processed, self.logs, self.output):
            folder.mkdir(parents=True, exist_ok=True)
        return self


def source_dirs(name: str, *, create: bool = False) -> SourceDirs:
    """Folders for one source in ``SOURCES``; ``create=True`` makes them."""
    if name not in SOURCES:
        raise KeyError(f"Unknown source {name!r}. Known sources: {', '.join(SOURCES)}")
    dirs = SourceDirs(name, RAW / name, PROCESSED / name, LOGS / name, OUTPUT / name)
    return dirs.ensure() if create else dirs


# Shortcuts. Nothing is created on import; call .ensure() before writing.
COM_LEGACY = source_dirs("com_legacy")
COM_DBCOMP = source_dirs("com_dbcomp")
COM_REGISTRY = source_dirs("com_registry")
COM_MANUAL = source_dirs("com_manual")
FINAL_MANIFEST = source_dirs("final_manifest")
COURT_INFOCURIA = source_dirs("court_infocuria")
COURT_REGEX = source_dirs("court_regex")
CITATION_NETWORK = source_dirs("citation_network")


def repo_path(path: Path | str) -> str:
    """Path as stored in tables: relative to the project root, with ``/``.

    Paths outside the project are returned absolute (with ``/``).
    """
    path = Path(path).expanduser()
    # abspath keeps symbolic links (e.g. data/ linked to another drive), so a
    # file reached through output/ is still stored as output/...
    for candidate, root in (
        (Path(os.path.abspath(path)), Path(os.path.abspath(PROJECT_ROOT))),
        (path.resolve(), PROJECT_ROOT),
    ):
        try:
            return candidate.relative_to(root).as_posix()
        except ValueError:
            continue
    return path.resolve().as_posix()


def resolve_repo_path(value: Any) -> Path | None:
    """Turn a path stored in a table back into an absolute path.

    Accepts repository-relative paths (``output/...``), Windows separators,
    and absolute paths written on another machine: if such a path contains
    the repository folder name (``ec_cjeu`` or ``eccjeu``) and the file
    exists below this project root, that file is returned. Empty values
    give ``None``.
    """
    text = str(value if value is not None else "").strip().replace("\\", "/")
    if not text or text.lower() in {"nan", "none", "<na>"}:
        return None

    path = Path(text).expanduser()
    if not path.is_absolute() and not re.match(r"^[A-Za-z]:/", text):
        parts = path.parts
        # Old rows sometimes start with the repository folder name itself.
        if parts and parts[0] in REPOSITORY_FOLDER_NAMES and not (PROJECT_ROOT / path).exists():
            path = Path(*parts[1:]) if len(parts) > 1 else Path()
        return Path(os.path.abspath(PROJECT_ROOT / path))

    if path.exists():
        return Path(os.path.abspath(path))
    parts = Path(text).parts
    for name in REPOSITORY_FOLDER_NAMES:
        if name in parts:
            candidate = PROJECT_ROOT.joinpath(*parts[parts.index(name) + 1:])
            if candidate.exists():
                return Path(os.path.abspath(candidate))
    return path


def safe_filename(value: Any, fallback: str = "file", *, from_url: bool = False) -> str:
    """ASCII file name made of letters, digits, ``.``, ``_`` and ``-``.

    Slashes become ``-`` (so ``IV/30.064`` -> ``IV-30.064``), whitespace and
    other characters become ``_``. With ``from_url=True`` the value is
    treated as a URL: the query string and fragment are dropped, the last
    path segment is taken and URL-decoded (``.../a%20b.pdf?x=1`` -> ``a_b.pdf``).
    """
    text = "" if value is None else str(value).strip()
    if text.lower() in {"nan", "none", "<na>"}:
        text = ""
    if from_url:
        text = unquote(text.split("?")[0].split("#")[0].rstrip("/").rsplit("/", 1)[-1])
    text = text.replace("/", "-").replace("\\", "-")
    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"[^A-Za-z0-9._-]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("._-")
    return text or fallback


def text_path_for(raw_path: Path | str, text_dir: Path, *, prefix_format: bool = False) -> Path:
    """Where the extracted text of ``raw_path`` goes inside ``text_dir``.

    ``prefix_format=False``: ``decision.pdf`` -> ``decision.txt`` (Commission
    notebooks). ``prefix_format=True``: ``decision.pdf`` -> ``pdf_decision.txt``
    (02_court/04, where one document can exist as both PDF and HTML).
    """
    raw_path = Path(raw_path)
    if prefix_format:
        return text_dir / f"{raw_path.suffix.lower().lstrip('.')}_{raw_path.stem}.txt"
    return text_dir / raw_path.with_suffix(".txt").name


def describe_layout() -> str:
    """Short text listing the main folders and whether each exists."""
    rows = [("PROJECT_ROOT", PROJECT_ROOT)] + [
        (name, folder) for name, folder in (
            ("CODE", CODE), ("UTIL", UTIL), ("INPUT", INPUT), ("DATA", DATA),
            ("LOGS", LOGS), ("OUTPUT", OUTPUT), ("ANALYSIS", ANALYSIS),
        )
    ]
    lines = [
        f"{name:<13} {repo_path(folder) if name != 'PROJECT_ROOT' else folder}"
        f"{'' if folder.exists() else '   (not created yet)'}"
        for name, folder in rows
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    print(describe_layout())
