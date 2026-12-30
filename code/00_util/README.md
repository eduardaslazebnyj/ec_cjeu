# code/00_util — shared helpers

Code that several notebooks in `01_commission`, `02_court`, `03_matching` and
`05_citation_network` used to define for themselves. Each module is plain Python with no
notebook state, so a notebook only keeps what is specific to its source.

| module | what it holds |
|---|---|
| `paths.py` | the folder layout, `PROJECT_ROOT`, the four folders of every source (`COURT_INFOCURIA.output`, …), repository-relative paths, file names |
| `identifiers.py` | Commission case numbers, published references, CELEX and C-numbers; court case numbers; the regexes that find them in court documents and the keys used to match them; `find_court_references`, which finds court case numbers in court and Commission documents (Section 3, used by `05_citation_network`) |
| `table_io.py` | reading tables as text, writing .csv/.xlsx safely (`export_tables` writes the CSVs and a formatted workbook from the same tables), checksums, timestamps, small cell helpers |
| `state.py` | JSONL checkpoints: append, read the latest record per item, decide whether earlier work can be reused |
| `text_extraction.py` | PDF/HTML/text → clean UTF-8 text: PyMuPDF → pdftotext → MinerU OCR, encoding detection, quality checks that work for any alphabet |
| `llm.py` | calls to the local Gemma models through vLLM, the server's version and model, JSON parsing, head-and-tail snippets |
| `web.py` | download session, pauses between requests, saving one file with its checksum |
| `document_extracts.py` | the extracts of a long document that a language model reads (beginning, end, a window around every hit, within a character limit), the split of a document's identifiers into several requests, and the checks of the model's answers (mistyped job IDs, partial answers); used by `05_citation_network/02` and `04` |

Run `python code/00_util/paths.py` to print the folder layout and check
that the root is found.

## Using it from a notebook

Python cannot `import 00_util` (a name may not start with a digit), so the
folder is put on the import path instead. Put this at the top of the
notebook's first code cell:

```python
import sys
from pathlib import Path

for _parent in (Path.cwd(), *Path.cwd().parents):
    if (_parent / "code" / "00_util").is_dir():
        sys.path.insert(0, str(_parent / "code" / "00_util"))
        break
else:
    raise FileNotFoundError("code/00_util not found above the current folder.")

from paths import PROJECT_ROOT, INPUT, COURT_INFOCURIA
from table_io import read_table, write_table, utc_now_iso
```

The same snippet works from `analysis/` and from the project root.
Because the folder goes first on the import path, these module names win
over installed packages with the same name. None of them is a standard
Python module; `table_io` is deliberately not called `tables`, which is the
import name of PyTables (used by pandas for HDF5 files).

## Project root

`PROJECT_ROOT` is the folder two levels above `paths.py`, whatever folder
Jupyter was started in. To point the code at another copy (e.g. code on a
laptop, data on a server), set the environment variable
`ECCJEU_PROJECT_ROOT`. The root must contain `code/`, `input/` and
`output/`; otherwise importing `paths` stops with a message naming what is
missing.

## Requirements

`pandas`, `openpyxl`, `requests` for everything; `pymupdf`,
`beautifulsoup4` and `charset-normalizer` for text extraction; `httpx`
for `llm.py`. `pdftotext` (Poppler) and `mineru` are used when they are on
the PATH; `text_extraction.available_tools()` reports which are found.

## Checks

`identifiers.py` runs the unit checks from 03_matching/03, and those of the court
case finder, every time it is imported; `document_extracts.py` checks its helpers in
the same way. Before these modules were added they were compared with the
existing outputs and the notebooks' own functions: see `MIGRATION.md`.
