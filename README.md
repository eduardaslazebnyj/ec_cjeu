# ec_cjeu — linking European Commission antitrust decisions to the EU courts

Code for building a dataset of European Commission antitrust decisions
(1964–2025) and the proceedings before the EU courts that challenged them.

When the European Commission adopts a decision under Articles 101 or 102 TFEU
(or their predecessors), the companies concerned can challenge it before the
General Court, and the General Court's judgment can in turn be appealed to the
Court of Justice. Before 1989, when the General Court (then the Court of First
Instance) was created, challenges went directly to the Court of Justice. One
Commission decision can therefore start several court proceedings, which may be
joined and may be appealed further. We call such a sequence an **appeal chain**.

The Commission's decisions and the courts' proceedings are published in separate
places, with identifiers that changed over the decades. This repository collects
both sides, finds the references to Commission decisions in court documents,
decides which of those references are direct challenges and which are ordinary
citations, and links each court proceeding to the decision it challenges.

```mermaid
flowchart LR
    subgraph COM["Commission decisions"]
        L[Legacy pages 1964–2000] --> M[Merged decision list]
        R[Case registry] --> M
        D[DB-COMP] --> M
        X[Manual additions] --> M
    end
    subgraph CUR["EU courts"]
        I[InfoCuria cases and documents] --> T[Court document texts]
        I --> A[Court-to-court appeals]
    end
    T --> RX[Regex: references to Commission decisions]
    RX --> LLM[Gemma: direct challenge or citation]
    LLM --> LINK[Decision-to-court links]
    M --> LINK
    LINK --> V[Validation against CGS2004]
```

**Status:** research code accompanying a Data Descriptor in preparation for
*Scientific Data*. The released dataset will be deposited on Zenodo; its DOI
will be added here. The notebooks are run by hand, in order, by one operator.
They are not a packaged software tool.

---

## What the dataset contains

Counts from the current working version. They will change after validation and
are not final.

| Item | Count |
|---|---|
| Commission decisions (1964–2025) | 816 |
| Court-to-court appeal links (InfoCuria) | 7,638 |
| References to Commission decisions found in court documents | 39,403 |
| …of which classified as direct challenges | 2,130 |
| Commission decisions linked to at least one direct challenge | 255 |

The released dataset will contain separate tables for Commission decisions,
court proceedings, court documents, decision-to-court links, court-to-court
appeals, joined cases and citations, each with a data dictionary.

---

## Sources

| Source | What is taken from it | Notebook |
|---|---|---|
| Commission DG Competition legacy pages, `http://ec.europa.eu/competition/antitrust/closed/en/{year}.html` | Yearly lists of antitrust cases closed by formal decision, 1964–2000 | `01_commission/01` |
| EUR-Lex, `https://eur-lex.europa.eu/legal-content/{LANG}/TXT/{HTML\|PDF}/?uri=CELEX:{celex}` | Decision texts by CELEX number | `01_commission/01` |
| Commission antitrust case registry, `input/case-data-AT.json` (downloaded June 2026) | Case and decision metadata and linked documents for the modern period | `01_commission/06` |
| [DB-COMP](https://db-comp.eu/) | Commission decisions (Agreement and Dominance records), used to find omissions | `01_commission/03` |
| Manually identified decisions, `input/commission_manual_injection.csv` | Decisions found missing in the comparisons below | `01_commission/09` |
| [InfoCuria](https://infocuria.curia.europa.eu/) | Court of Justice (`C-`) and General Court (`T-`) cases, their documents, joined cases and appeals | `02_court/01–03` |
| CGS2004 reference dataset, `input/cgs_decisions_1964_2004.xlsx` | Hand-coded decisions and court follow-up up to 2004, used for validation | `03_matching/04` |

CGS2004 is the hand-coded dataset underlying Carree, Günster & Schinkel,
*European Antitrust Policy 1957–2004: An Analysis of Commission Decisions*,
Review of Industrial Organization 36(2), 97–131 (2010),
[doi:10.1007/s11151-010-9237-9](https://doi.org/10.1007/s11151-010-9237-9).

---

## Key terms

- **Decision** — one formally adopted Commission act. A Commission case can
  produce several decisions (for example an interim measure and a final
  decision), and one decision can be published as several documents (languages,
  HTML and PDF). The decision is the unit of the Commission tables.
- **Proceeding** — one court case, identified by InfoCuria's `procedureId`. Cases
  that were joined keep their own identifiers and are grouped by `proceeding_id`.
- **Direct challenge** (direct appeal) — a court proceeding whose subject is the
  annulment or review of that Commission decision, or an appeal continuing such a
  proceeding.
- **Citation** — any other reference to a Commission decision in a court
  document. Citations are given a role: `legal_substantive`,
  `background_historical`, `procedural_evidentiary`, `remedy_fine_penalty` or
  `unclear`.
- **Identifiers** —
  Commission case numbers (`IV/61`, `COMP/37.792`, `AT.39904`);
  published decision references (`98/531/EC`);
  CELEX numbers (`31964D0233`);
  court case numbers (`T-201/04`, `C-413/14`, or `6/72` before 1989);
  `manifest_row_id` (`commission_0001`, …), the dataset's own decision identifier.
  Where one case number covers several decisions adopted on the same date, the
  dataset adds a letter (`400 A`, `400 B`); these letters are not official.

---

## Pipeline

Run the notebooks in the order below. Each notebook reads the outputs of the ones
before it.

### 1. Commission decisions — `code/01_commission/`

| Notebook | What it does |
|---|---|
| `01_download_com_legacy` | Downloads the 37 yearly legacy pages, parses each listed decision, downloads the decision texts from EUR-Lex (English HTML first, then English PDF, then German and French) |
| `02_process_com_legacy` | Extracts text from the legacy documents |
| `03_download_dbcomp` | Downloads DB-COMP records and their PDF files |
| `04_process_dbcomp` | Extracts text from the DB-COMP documents |
| `05_classify_dbcomp` | Screens DB-COMP documents with Gemma: substantive decision, rejection of complaint, press release or other |
| `06_download_com_registry` | Structures the Commission registry snapshot into case, decision and document tables, and downloads the decision documents |
| `07_process_com_registry` | Extracts text from the registry documents |
| `08_classify_antitrust_registry` | Classifies each registry document with Gemma by its own content, and extracts dates |
| `09_download_com_manual` | Downloads the manually identified decisions |
| `10_process_com_manual` | Extracts text from the manually added documents |
| `11_prepare_final_manifest` | Combines the four sources into one file-level manifest with `manifest_row_id` |
| `12_classify_final_manifest` | Extracts case numbers, dates, CELEX numbers and decision references from each document with Gemma |
| `13_merge_final_manifest` | Merges rows that describe the same decision, using `input/final_commission_merge_input.xlsx` |
| `14_filter_relevant_manifest` | Keeps the decision types in scope, using the rules in `input/document_class_complete_rules.xlsx`; result: `output/final_manifest/filtered_final_manifest.xlsx` |

Text extraction is the same in every `process` notebook: HTML is decoded and
cleaned; PDFs are read with PyMuPDF, then with `pdftotext -layout` if the text
looks broken, then with MinerU OCR if it still does. Simple technical checks
(characters per page, encoding errors, fragmented words) decide when to fall back.

### 2. Court proceedings — `code/02_court/`

| Notebook | What it does |
|---|---|
| `01_build_court_case_collection` | Finds `C-` and `T-` cases through six complementary InfoCuria searches (four by date, two by case number) |
| `02_build_court_document_collection` | Retrieves procedural metadata and the list of documents for every case; groups joined cases into proceedings; builds the court-to-court appeal table |
| `03_download_court_documents` | Downloads the relevant documents (judgments, orders and related decisions) in the preferred language and format |
| `04_process_court_documents` | Extracts text from the court documents |

### 3. Linking courts to decisions — `code/03_matching/`

| Notebook | What it does |
|---|---|
| `01_court_decision_regex` | Finds candidate references to Commission decisions in the court texts: case numbers, published decision references and CELEX numbers. Patterns are deliberately broad and allow for spacing, punctuation and OCR errors |
| `02_classify_relationship_direct_appeals` | Gemma reads each court document with its candidate references and decides, for each, whether the proceeding directly challenges that decision; if not, it assigns a citation role |
| `03_match_to_manifest` | Matches the references to the decision list. Where a direct challenge matches several decisions, Gemma reads the judgment to pick the contested one; unresolved cases are kept and flagged |
| `04_compare_cgs2004_to_manifest` | Compares decisions and court links up to 2004 with the CGS2004 reference dataset, and produces a review queue and agreement tables |

### 4. Citation network — `code/04_citation_network/` (in development)

Notebooks that classify court-to-court citations and validate the Commission
references more broadly. They are still being consolidated; file names with
version numbers and copy suffixes will be cleaned up before the release.

---

## Requirements

- **Python 3.12** and the packages in [requirements.txt](requirements.txt).
- **Playwright's Chromium** for notebook `01_commission/09`:
  `playwright install chromium`.
- **Poppler** (`pdftotext`) on the `PATH`, for the native PDF fallback.
- **MinerU** for OCR of scanned PDFs. The notebooks call the `mineru` command
  (or the older `magic-pdf`). A GPU makes OCR much faster.
- **A vLLM server** for the classification notebooks, serving
  `google/gemma-4-31B-it` (document classification, direct challenges, matching)
  and `google/gemma-4-26B-A4B-it` (validation of regex candidates) through an
  OpenAI-compatible endpoint. Configure it with environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `VLLM_BASE_URL` | `http://localhost:8000/v1` | Address of the vLLM server |
| `VLLM_API_KEY` | `EMPTY` | Key, if the server requires one |
| `VLLM_MODEL` | `google/gemma-4-31B-it` | Model name |

## Installation

```bash
git clone https://github.com/eduardaslazebnyj/ec_cjeu.git
cd ec_cjeu
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium
```

## Running

Start Jupyter from the repository root and run the notebooks in the order above:

```bash
.venv/bin/jupyter lab
```

- All paths are relative to the repository root and follow the folder structure
  of the released dataset.
- Downloads are resumable. Each download notebook keeps a log of its attempts in
  `logs/<source>/download_state.jsonl` and skips what is already on disk.
- LLM classifications are checkpointed to JSONL as they run, so an interrupted
  run continues where it stopped.
- The LLM steps need the vLLM server running. Their results are not exactly
  reproducible run to run; the model outputs used for the release are deposited
  with the dataset.

---

## Repository structure

```text
ec_cjeu/
├── code/
│   ├── 01_commission/        # Commission sources → one decision list
│   ├── 02_court/             # InfoCuria cases, documents, appeals
│   ├── 03_matching/          # references → direct challenges → links → validation
│   └── 04_citation_network/  # citation classification (in development)
├── input/                    # source snapshots and hand-curated tables (below)
├── output/                   # tables produced by the notebooks
│   ├── com_legacy/  com_dbcomp/  com_registry/  com_manual/
│   ├── final_manifest/       # the merged and filtered decision list
│   ├── court_infocuria/      # cases, documents, appeals
│   └── court_regex/          # references, direct challenges, matches
├── data/                     # not in git: raw downloads and extracted text
│   ├── raw/<source>/
│   └── processed/<source>/
├── logs/                     # not in git: download and processing logs
├── requirements.txt
└── LICENSE
```

### Input files

| File | Content |
|---|---|
| `case-data-AT.json` | Snapshot of the Commission antitrust case registry (June 2026) |
| `commission_manual_injection.csv` | Decisions added by hand, with source URLs |
| `final_commission_merge_input.xlsx` | Hand-checked merge groups: rows that describe the same decision |
| `document_class_complete_rules.xlsx` | Keep or exclude rules for each document class |
| `infocuria_manual_citations.xlsx` | Hand-curated court documents citing Commission decisions |
| `cgs_decisions_1964_2004.xlsx` | CGS2004 reference dataset |

`andrea_input.*`, `com_final_commission.xlsx`, `commission_manifest_editable.csv`
and `final_commission_manifest_manual_changes.xlsx` are earlier working files and
will be removed or renamed before the release.

---

## Validation

Up to 2004 the dataset is compared with the CGS2004 reference dataset
(`03_matching/04`): first which decisions both contain, then whether they
link the same court cases to each decision. Every disagreement is checked by
hand against Curia and EUR-Lex. Precision and recall are computed from those
hand-checked decisions. A hand-labelled sample of references from after 2004
checks the language-model classifications for the later period.

## Known limitations

- The legacy pages were maintained by hand and contain errors. The parser keeps
  the text as published.
- Decisions adopted before 1973 often have no English version; the German or
  French text is used instead.
- Rejections of complaints are not part of the decision list, although they can
  be challenged in court.
- Some decisions could not be retrieved from any source.
- Some direct challenges match several candidate decisions and could not be
  resolved automatically; they are flagged as unresolved.
- Language-model outputs vary between runs.

---

## Related project

[cartelex](https://github.com/myjob/cartelex) extracts structured facts (parties, fines,
cartel periods, leniency, sectors) from the same Commission decisions with a
retrieval and language-model pipeline. It reads the decision list produced here
(`filtered_final_manifest.xlsx`) and is published separately.

## Citation

Lazebnyj, E., Günster, A. & Bellert, N. *Reconstructing the appeal chains of
European Commission antitrust decisions* (in preparation). The citation and the
dataset DOI will be added on publication.

## License

The code is licensed under the MIT License (see [LICENSE](LICENSE)). The
dataset will carry its own license on Zenodo. Commission and Court documents
remain subject to the reuse terms of EUR-Lex, the European Commission and
the Court of Justice of the European Union.

## Authors

- Eduardas Lazebnyj — construction of the dataset and code
- Andrea Günster — project lead
- Nicole Bellert — data processing and feature extraction methods

## Funding

Eduardas Lazebnyj was supported by a DIZH Fellowship awarded through ZHAW digital
as part of the Digitalization Initiative of the Zurich Higher Education
Institutions (DIZH).
