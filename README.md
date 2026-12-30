# ec_cjeu — linking European Commission antitrust decisions to the EU courts

Code for building a dataset of European Commission antitrust decisions, from 1964
onwards, and of the proceedings before the EU courts that challenged them.

When the European Commission adopts a decision under Articles 101, 102 or 106 TFEU
(or their predecessors, Articles 85, 86 and 90 EEC and 81, 82 and 86 EC), the
undertakings concerned can ask the General Court to annul it (Article 263 TFEU),
and the General Court's judgment can be appealed to the Court of Justice. Before
1989, when the General Court (then the Court of First Instance) was created,
challenges went directly to the Court of Justice. One Commission decision can
therefore start several court proceedings, which may be joined and may be appealed
further. Such a sequence is referred to here as an **appeal chain**.

The Commission's decisions and the courts' proceedings are published in separate
places, with identifiers that changed over the decades. No single source lists all
decisions. This repository therefore

1. collects Commission decisions from four sources and turns their documents into
   one list of individual decisions (`code/01_commission/`);
2. collects the cases and documents of the Court of Justice and the General Court,
   with the appeals between them (`code/02_court/`);
3. finds the references to Commission decisions in the court documents, decides
   which are direct challenges and which are ordinary citations, and links each
   court proceeding to the decision it challenges (`code/03_matching/`);
4. describes the result in figures for the Data Descriptor (`code/04_analysis/`).

Separately, and not part of the released dataset, `code/05_citation_network/`
builds a citation network of court cases and Commission decisions from the same
documents.

```mermaid
flowchart LR
    subgraph COM["Commission decisions (01_commission)"]
        R[Case registry<br/>01–03] --> F[One row per document<br/>11–12]
        L[Historical index 1964–2000<br/>04–05] --> F
        D[DB-COMP<br/>06–08] --> F
        X[Additions from the CGS list<br/>09–10] --> F
        F --> H[Merged by hand<br/>into decisions, 13]
        H --> S[Decisions in scope<br/>14]
    end
    subgraph CUR["EU courts (02_court)"]
        I[InfoCuria cases<br/>01] --> C[Documents, joined cases,<br/>appeals, 02]
        C --> T[Court document texts<br/>03–04]
    end
    T --> RX[References to Commission<br/>decisions, 03_matching/01]
    RX --> LLM[Direct challenge or<br/>citation, 02]
    LLM --> LINK[Decision-to-court<br/>links, 03]
    S --> LINK
    LINK --> V[Comparison with<br/>CGS2004, 04]
    LINK --> CL[Manual correction<br/>of the links, 05]
    CL --> FIG[Figures<br/>04_analysis]
    V --> FIG
```

**Status:** research code accompanying a Data Descriptor in preparation for
*Scientific Data*. The released dataset will be deposited on Zenodo; its DOI will be
added here. The notebooks are run by hand, in order, by one operator; they are not a
packaged software tool.

---

## What the dataset contains

The released dataset will contain separate tables, each with a data dictionary, for

- **Commission decisions:** one row per decision, with its dates, case numbers,
  CELEX numbers, published decision references, decision type and source documents;
- **court proceedings and court documents** of the Court of Justice and the General
  Court, with joined cases grouped into proceedings;
- **court-to-court appeals:** which case is an appeal against which;
- **decision-to-court links:** which court proceedings directly challenge which
  Commission decision, with the step that established each link (a unique
  identifier, a date rule or the language model) and any manual correction;
- **citations:** other references to Commission decisions in court documents, with
  their role.

---

## Key terms

- **Decision** — one formally adopted Commission act. It is the unit of the
  Commission tables. A Commission **case** (an administrative proceeding) can produce
  several decisions, for example an infringement decision and a later amending
  decision. One decision can be published as several **documents**: language
  versions, HTML and PDF, an Official Journal summary, a press release.
- **Scope** — the decisions that start appeal chains: operative Commission decisions
  in antitrust proceedings, namely infringement and prohibition decisions, decisions
  imposing fines, commitment and settlement decisions, interim measures,
  state-measure decisions under Article 106 TFEU and its predecessors, amending and
  re-adopted decisions, and, under Regulation 17/62, exemption and
  negative-clearance decisions. Not in scope: documents that are not decisions (press
  releases, summaries and notices, Advisory Committee opinions, hearing officer
  reports, market tests, informal guidance letters) and, by choice of the study,
  rejections of complaints, closures of proceedings, inspection orders and decisions
  enforcing periodic penalty payments. Challengeability is the motivation, not the
  test: a rejection of a complaint can be challenged too, but is not part of the
  study. The rules are recorded in `input/document_class_complete_rules.xlsx`.
- **Preliminary and final scope flags** — the earlier notebooks only suggest what is
  in scope; the decision is taken in `01_commission/14`.

  | Column | Set in | Meaning |
  |---|---|---|
  | `relevant` | `01_commission/01` | the registry's label suggests an in-scope decision |
  | `is_commission_decision`, `in_study_scope` | `01_commission/03`, `08` | a language model's reading of the document itself (`include` in `08` equals `in_study_scope`) |
  | `KEEP` / `DELETE` | `01_commission/14` | the final rule for each class label, applied to the merged decisions |

- **Proceeding** — one court case, identified by InfoCuria's `procedureId`. Cases
  that were joined keep their own identifiers and are grouped by `proceeding_id`.
- **Direct challenge** (direct appeal) — a court proceeding whose subject is the
  annulment or review of that Commission decision, or an appeal continuing such a
  proceeding.
- **Judgments only (design choice)** — the court side is built from the courts' decisions
  on the merits: judgments (including those not published in the European Court
  Reports, `ARRET_NP`), their summaries and rectifications, and review decisions.
  Court orders are listed in the case tables but not downloaded or searched, so a
  challenge that ended by order (withdrawn, removed from the register, inadmissible)
  is not linked to its decision. The dataset records which decisions were challenged
  and decided by judgment.
- **Citation** — any other reference to a Commission decision in a court document.
  Citations are given a role: `legal_substantive`, `background_historical`,
  `procedural_evidentiary`, `remedy_fine_penalty` or `unclear`.
- **Resolution** — a direct challenge identified only by a case number can match
  several decisions of that case. Each such challenge is narrowed down to the
  contested decision (or decisions, where one action is directed against several)
  and receives a status: `resolved`, `no_matching_decision` (no candidate can be the
  contested act, for instance an inspection decision absent from the Commission data),
  or `unresolved`. See `03_matching/03`.
- **Identifiers** —
  Commission case numbers (`IV/61`, `COMP/37.792`, `AT.39904`);
  published decision references (`98/531/EC`);
  CELEX numbers (`31964D0233`);
  court case numbers (`T-201/04`, `C-413/14`, or `6/72` before 1989);
  `manifest_row_id` (`commission_0001`, …), the row number of the Commission
  document table, and `source_key`, the row's fixed identifier in its source.
  Where one case number covers several decisions adopted on the same date, the
  dataset adds a letter to the case number (`IV/33.133-B`, `IV/512A`); these letters
  are not official. A **decision group** (`candidate_to_merge`) is the number given by
  hand to all documents of one decision; it identifies a decision throughout the
  matching.

---

## Sources

| Source | What is taken from it | Collected | Notebooks |
|---|---|---|---|
| [Commission antitrust case registry](https://data.europa.eu/data/datasets/18489cb7-bce7-4d44-a138-795b390d2109~~1?locale=en), `input/case-data-AT.json` | Cases, decisions and linked documents of the Commission's current case registry | snapshot of 30 June 2026 (see [Source data](#source-data)) | `01_commission/01–03` |
| Historical index of DG Competition, `http://ec.europa.eu/competition/antitrust/closed/en/{year}.html` | Yearly lists of antitrust cases closed by formal decision, 1964–2000 | cached pages; retrieval recorded in `source_pages` | `01_commission/04–05` |
| [EUR-Lex](https://eur-lex.europa.eu/) | Decision texts by CELEX number or Official Journal reference | at download | `01_commission/01, 04, 09` |
| [DB-COMP](https://db-comp.eu/) (Stylianou & Iacovides) | An independent academic collection of Commission decisions (case types *Agreement* and *Dominance*) | June 2026 update; query in `data/raw/com_dbcomp/html/query.json` | `01_commission/06–08` |
| CGS list, `input/cgs_decisions_1964_2004.xlsx` | Decisions missing from the three sources above, searched for one by one (`input/commission_manual_injection.csv`); reference for the validation | hand-coded; the latest decision listed is of 29 December 2003 | `01_commission/09–10`, `03_matching/04` |
| [InfoCuria](https://infocuria.curia.europa.eu/) | Court of Justice (`C-`) and General Court (`T-`) cases, their documents, joined cases and appeals | at run time; state in `logs/court_infocuria/` | `02_court/01–04` |

The CGS list is the hand-coded dataset underlying Carree, Günster & Schinkel,
*European Antitrust Policy 1957–2004: An Analysis of Commission Decisions*,
Review of Industrial Organization 36(2), 97–131 (2010),
[doi:10.1007/s11151-010-9237-9](https://doi.org/10.1007/s11151-010-9237-9).
Obvious errors in the CGS list (case numbers, dates, court case numbers without
prefix) are corrected in a reviewed copy, `input/cgs2004_appeals_reviewed.xlsx`,
which `03_matching/04` reads instead of the original when it exists; every change is
recorded in its column `comments_on_change`, and the original file is left
unchanged.
DB-COMP is described in Stylianou & Iacovides, *The goals of EU competition law: a
comprehensive empirical investigation*, Legal Studies 42(4), 620–648 (2022),
[doi:10.1017/lst.2022.8](https://doi.org/10.1017/lst.2022.8).

---

## Pipeline

The notebooks run in the order below; each reads the outputs of those before it.
Each notebook opens with its purpose, its method and the files it reads and writes;
this section gives the overview.

### 1. Commission decisions — `code/01_commission/`

Four sources, each in three steps (download, extract text, and for two of them
classify), then four steps that turn their documents into decisions.

| Notebook | What it does |
|---|---|
| `01_download_com_registry` | Structures the registry snapshot into case, document, decision and file tables; downloads the linked documents (registry link, then EUR-Lex HTML and PDF, then the act-by-act Official Journal address) |
| `02_process_com_registry` | Extracts text from the registry documents |
| `03_classify_antitrust_registry` | Classifies each registry document from its own text with a language model, because a registry label does not always describe the linked file; extracts the document's dates |
| `04_download_com_legacy` | Reads the 37 yearly pages of the historical index (1964–2000), parses each entry and downloads the decision texts from EUR-Lex in English and German, HTML and PDF |
| `05_process_com_legacy` | Extracts text from the historical documents |
| `06_download_dbcomp` | Downloads the DB-COMP search results and their PDFs |
| `07_process_dbcomp` | Extracts text from the DB-COMP documents |
| `08_classify_dbcomp` | Classifies the DB-COMP documents with the same classes and instructions as `03`, since DB-COMP also contains rejections of complaints, press releases and summaries |
| `09_download_com_manual` | Downloads the decisions from the CGS list that the three sources did not provide and that could be found, and links each to its CGS entry |
| `10_process_com_manual` | Extracts text from these documents |
| `11_prepare_final_manifest` | Brings the four sources into one table, one row per document or source entry, and removes documents that are never decisions |
| `12_classify_final_manifest` | Reads case numbers, dates, CELEX numbers and decision references from each document with a language model, as candidates for the merging by hand |
| **manual step** | Merging only: rows that represent the same decision get the same `candidate_to_merge` number in `analysis/final_commission_manifest_merge_input/final_commission_merge_input.xlsx` (sheet `files`), a copy of `12`'s output. Done by hand because identifiers, dates and metadata are inconsistent or wrong across sources; the final check that each row is one decision (see `13`). Wrong case numbers, dates and titles are corrected in the same file, and duplicate decisions found later (the same decision recorded once with its adoption date and once with its publication date) are merged there |
| `13_merge_final_manifest` | Merges the rows of each decision |
| `14_filter_relevant_manifest` | Keeps the decisions in scope that have a date and a downloaded document; result: `output/final_manifest/filtered_final_manifest.xlsx` (791 decisions in the current version; 697 merged decisions excluded, with their reasons) |

**Text extraction** is the same in every `process` notebook (described in
`01_commission/02`): HTML is decoded and cleaned; PDFs are read with PyMuPDF, then
with `pdftotext -layout`, then with MinerU OCR, moving on only when simple technical
checks fail (too little text, too few characters per page, encoding errors,
fragmented words). Texts that still fail are kept and marked `review`.

### 2. Court proceedings — `code/02_court/`

| Notebook | What it does |
|---|---|
| `01_build_court_case_collection` | Finds `C-` and `T-` cases through six complementary InfoCuria searches (four by date, two by case number) |
| `02_build_court_document_collection` | Retrieves the procedural metadata and the list of all documents of every case; groups joined cases into proceedings (`proceeding_id`); builds the court-to-court appeal table. Marks the documents used later (`relevance_flag`: judgments, their rectifications and related decisions) without removing any |
| `03_download_court_documents` | Downloads the marked documents, preferring English, then German, then French, and HTML before PDF |
| `04_process_court_documents` | Extracts text from the court documents |

### 3. Linking the courts to the decisions — `code/03_matching/`

| Notebook | What it does |
|---|---|
| `01_court_decision_regex` | Finds candidate references to Commission decisions in the court texts: case numbers, published decision references and CELEX numbers. The patterns are deliberately broad and allow for spacing, punctuation and OCR errors |
| `02_classify_relationship_direct_appeals` | A language model reads each court document with its candidate references and decides, for each, whether the proceeding directly challenges that decision; if not, it assigns a citation role |
| `03_match_to_manifest` | Matches the references to the merge input and the decision list, treating all documents of one decision group as one decision. A direct challenge that matches several decisions is narrowed down in a fixed order: a decision adopted after the action was lodged is removed (date check); the adoption date of exactly one candidate in the passage around the reference decides; otherwise the model reads the judgment and chooses one or more candidates, quoting the passage that identifies them. Each challenge records its status and the step that settled it (`resolution_status`, `resolution_method`). Writes the links into both Commission tables and, per court procedure, into `court_decision_links` and `court_cases` |
| `04_compare_cgs2004_to_manifest` | Compares the decisions and court links with the CGS list, for decisions adopted up to 31 December 2003 (the end of the CGS list): completeness in both directions (retained, excluded by the scope rules, several candidate decisions, not found) and the direct challenges per decision and per link (precision, recall, specificity, accuracy, F1, with Wilson intervals). Decisions of one dossier adopted on the same day are told apart by their titles. Produces three summary tables (also as `.tex`), a crosswalk and a review queue. Measures the links before manual correction |
| `05_project_cleaned_links` | First run: writes a correction file for the Commission side, `analysis/court_links_cleaning/commission_decisions_cleaned.xlsx`. After the links have been corrected there by hand, the second run carries the corrections over to the court side and writes `output/court_regex/court_manifest_matches_clean.xlsx`, with a list of the changes |

### 4. Figures — `code/04_analysis/`

| Notebook | What it does |
|---|---|
| `01_descriptive_figures` | Draws the figures of the Data Descriptor (Commission decisions, court proceedings, appeal chains, linking and validation) in a uniform monochrome style, as PDF and PNG in `analysis/figure_graphs/`. Run last, once the links have been corrected |

### 5. Citation network — `code/05_citation_network/` (not part of the dataset)

Citations among court cases and Commission decisions, built with the same methods as
`03_matching`: regex, a language model run in parallel through vLLM with a resumable
log, and matching. The notebooks and their output tables are in the repository; the
logs and the prepared extracts are not (`.gitignore`).

| Notebook | What it does |
|---|---|
| `01_court_case_regex` | Finds court case numbers (`C-12/85`, `T-201/04 P`, and before 1989 `Case 12/85`, including lists of joined cases) in all court documents |
| `02_classify_court_to_court` | Assigns each cited case a role (`legal_substantive`, `procedural_evidentiary`, `background_historical`, `remedy_fine_penalty`, `current_case_identifier`, `unclear`). A document's own and joined cases are not sent; answers of the earlier notebook `998` are reused |
| `03_commission_regex` | Finds court case numbers and Commission identifiers in the Commission documents of the merge input; marks references to the document's own decision and to directives and regulations |
| `04_classify_commission_citations` | The same roles for the references in Commission documents, plus `not_a_reference` for false hits |
| `05_match_citations` | Matches court case numbers to procedures and Commission identifiers to decision groups (with a date check: a document cannot cite a later decision) |
| `06_build_network` | Builds the node table (court procedures, Commission decisions) and the edge table: citations court → court, court → Commission, Commission → court, Commission → Commission, direct challenges (from `03_matching`) and appeals (from `02_court`) |

The model in `02` and `04` reads extracts, not whole documents: the beginning, the
end and a window around every hit, at most 80,000 characters per request. The
extracts are written to text files under `data/temp/citation_network/` before any
request is sent, and a long document is split into several requests instead of being
set aside. `PREPARE_ONLY=1` stops after writing the extracts.

The earlier notebooks of this folder (`998_…`, `999_…` and the versioned files) are
kept for reference and will be moved to an `archive/` subfolder.

### Shared code — `code/00_util/`

Helper modules shared by the notebooks: folder layout (`paths`), reading
and writing tables (`table_io`), resumable logs (`state`), downloads (`web`), text
extraction (`text_extraction`), calls to the language model (`llm`), the
identifier patterns (`identifiers`) and the document extracts read by the language
model in the citation network (`document_extracts`). See
[code/00_util/README.md](code/00_util/README.md).

---

## Where to find what

| Looking for | File |
|---|---|
| The Commission decisions of the dataset | `output/final_manifest/filtered_final_manifest.xlsx` (sheet `filtered_manifest`; excluded decisions with reasons in `excluded`) |
| All Commission documents before merging | `output/final_manifest/final_commission_file_manifest.xlsx` |
| The merging decisions taken by hand | `analysis/final_commission_manifest_merge_input/final_commission_merge_input.xlsx` |
| The scope rules | `input/document_class_complete_rules.xlsx` |
| One Commission source in detail | `output/com_registry/`, `output/com_legacy/`, `output/com_dbcomp/`, `output/com_manual/` (CSV files, with an `.xlsx` copy for reading) |
| Court cases, documents and appeals | `output/court_infocuria/court_cases.*`, `court_documents.*`, `court_appeals.*` |
| References to Commission decisions in court documents | `output/court_regex/court_decision_regex.xlsx` |
| Direct challenges and citation roles | `output/court_regex/court_direct_appeals.xlsx` |
| Decision-to-court links, before manual correction | `output/court_regex/court_manifest_matches.xlsx` (sheets `references`, `commission_manifest`, `commission_merge_input`, `court_decision_links`, `court_cases`) |
| The manual corrections of the links | `analysis/court_links_cleaning/commission_decisions_cleaned.xlsx` |
| Decision-to-court links, corrected | `output/court_regex/court_manifest_matches_clean.xlsx` |
| Comparison with the CGS list | `output/court_regex/court_manifest_matches_cgs2004.xlsx` and the `.tex` tables next to it (`cgs2004_coverage.tex`, `cgs2004_appeal_validation.tex`, `cgs2004_appeal_metrics.tex`) |
| The figures | `analysis/figure_graphs/` |
| The citation network | `output/citation_network/` |
| Downloaded files and extracted texts | `data/raw/<source>/`, `data/processed/<source>/text/` (not in git) |
| What a notebook did on its last run | `logs/<source>/` (not in git), for example the model's choices among candidate decisions in `logs/court_regex/direct_appeal_match_resolution.jsonl` |

---

## Requirements

- **Python 3.12** and the packages in [requirements.txt](requirements.txt).
- **Playwright's Chromium** for `01_commission/09`: `playwright install chromium`.
- **Poppler** (`pdftotext`) on the `PATH`, for the second PDF method.
- **MinerU** for OCR of scanned PDFs (the `mineru` command). A GPU makes OCR much
  faster.
- **A vLLM server** for the language-model notebooks, serving
  `google/gemma-4-31B-it` through an OpenAI-compatible endpoint
  (`google/gemma-4-26B-A4B-it` for some validation steps). Configure it with
  environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `VLLM_BASE_URL` | `http://localhost:8000/v1` | Address of the vLLM server |
| `VLLM_API_KEY` | `EMPTY` | Key, if the server requires one |
| `VLLM_MODEL` | `google/gemma-4-31B-it` | Model name |
| `ECCJEU_PROJECT_ROOT` | the folder above `code/` | Repository root, if the notebooks are started elsewhere |
| `RUN_MODE` | `update` | Language-model notebooks: `update` sends only what has no successful answer; `redo_all` starts again; `rebuild_excel` only rebuilds the tables from the log |
| `CGS2004_FILE` | the reviewed copy if present, else the original | Another CGS file for `03_matching/04` |
| `COURT_TO_COURT_WORKERS`, `COMMISSION_CITATION_WORKERS` | `8` | Concurrent requests in `05_citation_network/02` and `04` |
| `PREPARE_ONLY` | `0` | `1`: `05_citation_network/02` and `04` write the document extracts and send nothing |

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

- All paths are relative to the repository root. Tables store paths as `data/...`.
- Downloads are resumable: each download notebook logs its attempts in
  `logs/<source>/` and reuses what is already on disk.
- Text extraction and language-model results are logged as they are produced, so an
  interrupted run continues where it stopped, and a result is reused only while its
  input (file checksum, text, metadata, model and version) is unchanged.
- Each processing notebook checks the downloaded files against the checksums
  recorded at download, so run each download notebook before its processing notebook.
- The merging step between `01_commission/12` and `13` is done by hand. Re-running
  `11` renumbers its rows; `source_key` identifies each row independently of that
  number.
- After `03_matching/03` and `04`, run `03_matching/05` once to create the correction
  file, correct the links there by hand, and run `05` again; then run the figures
  (`04_analysis/01`). A correction of the merge input requires `01_commission/13`,
  `14` and `03_matching/03`–`04` to be run again; `03` sends to the model only the
  challenges whose candidates have changed.
- The language-model steps need the vLLM server running. They run at temperature
  zero, but their results are not guaranteed to be identical between runs; the
  model outputs used for the release are deposited with the dataset, and the served
  model and vLLM version are logged with each result.

---

## Repository structure

```text
ec_cjeu/
├── code/
│   ├── 00_util/              # shared helper modules
│   ├── 01_commission/        # four Commission sources → one decision list
│   ├── 02_court/             # InfoCuria cases, documents, appeals
│   ├── 03_matching/          # references → direct challenges → links → validation → correction
│   ├── 04_analysis/          # figures for the Data Descriptor
│   └── 05_citation_network/  # citation network (not part of the dataset)
├── input/                    # source snapshots and hand-curated tables (below)
├── output/                   # tables produced by the notebooks
│   ├── com_registry/  com_legacy/  com_dbcomp/  com_manual/
│   ├── final_manifest/       # Commission documents, merged and filtered decisions
│   ├── court_infocuria/      # court cases, documents, appeals
│   ├── court_regex/          # references, direct challenges, links, validation
│   └── citation_network/     # citation network
├── data/                     # not in git: raw downloads and extracted text
│   ├── raw/<source>/
│   └── processed/<source>/
├── logs/                     # not in git: download, processing and model logs
├── analysis/                 # hand-curated working files and figures
│   ├── final_commission_manifest_merge_input/   # the merging by hand
│   ├── court_links_cleaning/                     # the manual correction of the links
│   └── figure_graphs/                            # figures of 04_analysis
├── requirements.txt
└── LICENSE
```

### Input files

| File | Content |
|---|---|
| `case-data-AT.json` | Snapshot of the Commission antitrust case registry (30 June 2026) |
| `cgs_decisions_1964_2004.xlsx` | The CGS list of decisions up to 2004, one row per decision (517). Notebook 09 uses `int_id`; notebook 04 uses `case_id` (the same number), `appeal` (1 if appealed), `appeal_court` (`no`, `CFI`, `ECJ`) and `court_case_linked` (the court cases; empty if none) |
| `cgs2004_appeals_reviewed.xlsx` | Optional: the CGS list with errors corrected after checking the published decisions, each change noted in `comments_on_change`; read by `03_matching/04` instead of the original |
| `cgs2004_appeal_review.csv` | Optional: court links of single decisions verified against official records, for `03_matching/04` |
| `commission_manual_injection.csv` | Decisions from the CGS list added by hand, with source URLs |
| `document_class_complete_rules.xlsx` | Keep or exclude rule for each class label |
| `infocuria_manual_citations.xlsx` | Hand-curated court documents citing Commission decisions |

The merging by hand is kept in `analysis/final_commission_manifest_merge_input/`
(see the manual step above); `input/final_commission_merge_input.xlsx` is an older
copy and is no longer read.

`andrea_input.*` (an earlier copy of the CGS list, with errors corrected in
`cgs_decisions_1964_2004.xlsx`), `com_final_commission.xlsx`, `commission_manifest_editable.csv` and
`final_commission_manifest_manual_changes.xlsx` are earlier working files and will be
removed or renamed before the release.

---

## Source data

### European Commission antitrust case registry

`input/case-data-AT.json` is the Commission's export of its antitrust and cartel cases:

- **Dataset:** EU Competition: Antitrust and Cartel case publications (European
  Commission, DG Competition)
- **Downloaded from:** https://data.europa.eu/data/datasets/18489cb7-bce7-4d44-a138-795b390d2109~~1?locale=en
- **Snapshot date:** 30 June 2026 (downloaded 30.06.2026)
- **SHA-256:** `7c099eeac9d689da9f0b4ec9aa5bd0efa41ddfbc9891bc85d3876431a205a9be`
- **Contents:** 751 cases
- **Read by:** `code/01_commission/01_download_com_registry.ipynb`, which records this
  date and the file's SHA-256 in its outputs (summary sheet of
  `output/com_registry/com_registry.xlsx`)

The page always serves the current export, so a new download will differ from this
file; the SHA-256 identifies the snapshot used here. A later export
(downloaded 17 December 2026, 762 cases, SHA-256
`d752f65434260b99c41ce5c31ed4e605fd8cee0211c728844c64b958b96696da`) was not used: it
leaves `caseInitiationDate` and `caseType` empty for every case.

---

## Validation

Up to the end of 2003, the last decision in the CGS list, the dataset is compared with the CGS list (`03_matching/04`): first which
decisions both contain, then whether they link the same court cases to each decision.
Disagreements are checked by hand against Curia and EUR-Lex, and precision and recall
are computed from those hand-checked decisions. A hand-labelled sample of references
from after 2003 checks the language-model classifications for the later period.

The comparison uses the links as produced by the code, before manual correction, so
that it measures the classification and matching themselves. With the CGS list as
reference, it reports, per decision, precision, recall, specificity, accuracy and
F1, and, per link between a decision and a court case, precision and recall, each
with a 95% Wilson interval; each disagreement is tagged with its likely cause
(missed, extra, joined case listed here only, appeal to the Court of Justice listed
by CGS). In the current version, the dataset finds the direct challenges of the
decisions in both lists with a precision and recall above 0.96 per decision and per
link; the remaining differences are mostly challenges from before 1988 whose
judgments cite the decision by its date only.

## Known limitations

- No source is complete, and some decisions could not be retrieved from any of them;
  the additions from the CGS list close some of these gaps.
- The historical index was maintained by hand and contains errors; the parser keeps
  the text as published.
- Decisions adopted before 1973 often have no English version; the German text is
  used instead.
- Source metadata (dates, case numbers) can be wrong; DB-COMP's dates, for example,
  are not always the adoption date. Metadata are kept as published and checked against
  the documents when rows are merged.
- By design, only judgments are searched (see *Judgments only* above): challenges that
  ended by order are not linked, although they did challenge the decision.
- Rejections of complaints are not part of the decision list, although they can be
  challenged in court.
- Some direct challenges match several candidate decisions. Most are settled by the
  date rules; the rest are decided by the language model from the judgment, and any
  challenge it cannot settle is flagged as unresolved.
- A direct challenge whose contested act is not in the Commission data (an inspection
  decision, a request for information) has no matching decision and is not linked.
- Older judgments often cite the contested decision only by its date; such references
  are not found by the identifier patterns.
- Decisions under Article 90(3) EEC addressed to Member States carry no case number
  in either source, so the comparison with the CGS list, which matches by case number
  and date, does not find them.
- Language-model outputs can vary between runs.

## Reuse of the sources

Commission documents are reused under the Commission's reuse policy (Decision
2011/833/EU) and EUR-Lex's terms; court documents under the terms of the Court of
Justice of the European Union. DB-COMP is freely accessible but states no explicit
open-data licence; the dataset distinguishes the Commission's documents from
DB-COMP's own metadata and selection.

---

## Related project

[cartelex](https://github.com/myjob/cartelex) extracts structured facts (parties,
fines, cartel periods, leniency, sectors) from the same Commission decisions with a
retrieval and language-model pipeline. It reads the decision list produced here
(`filtered_final_manifest.xlsx`) and is published separately.

## Citation

Lazebnyj, E., Günster, A. & Bellert, N. *Reconstructing the appeal chains of European
Commission antitrust decisions* (in preparation). The citation and the dataset DOI will
be added on publication.

## License

The code is licensed under the MIT License (see [LICENSE](LICENSE)). The dataset will
carry its own license on Zenodo. Commission and Court documents remain subject to the
reuse terms of EUR-Lex, the European Commission and the Court of Justice of the
European Union.

## Authors

- Eduardas Lazebnyj — construction of the dataset and code
- Andrea Günster — project lead
- Nicole Bellert — data processing and feature extraction methods

## Funding

Eduardas Lazebnyj was supported by a DIZH Fellowship awarded through ZHAW digital as
part of the Digitalization Initiative of the Zurich Higher Education Institutions
(DIZH).
