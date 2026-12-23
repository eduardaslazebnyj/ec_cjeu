# Moving the notebooks onto `00_util`

This file is the plan for amending the notebooks. For each notebook it
lists the local functions that a shared one replaces, then the places where
the shared version behaves differently, so nothing changes unnoticed. The
notebooks themselves have not been changed yet.

About 6,200 lines of function definitions in the 22 notebooks of
`01_commission`, `02_court` and `03_matching` have a shared replacement.

## How the shared modules were checked

Before any notebook uses them, the modules were compared with the
notebooks' own code and with the outputs already in `output/`:

| check | result |
|---|---|
| `identifiers.find_commission_references`: every hit in `output/court_regex/court_decision_regex.xlsx` (sheet `occurrences`) re-normalised | 73,045 / 73,045 identical |
| `identifiers.keys_for_value`: `lookup_keys` in `output/court_regex/court_manifest_matches.xlsx` (sheet `references`) | 39,043 / 39,043 identical; the 217 rows without keys also get none |
| `identifiers.parse_court_case_number`: `case_number_clean`, prefix, suffix, padded number and `internal_key` in `output/court_infocuria/court_cases_discovered.xlsx` | 57,413 / 57,413 identical |
| `identifiers.decision_keys` against 03_matching/04's `decision_identifiers` on the 816 rows of `filtered_final_manifest.xlsx` | identical |
| `text_extraction.extract_document` against 02_court/04's `process_pdf` / `process_non_pdf` on test files (text PDF, near-empty PDF, broken PDF, cp1252 HTML, UTF-8 HTML, Latin-1 text, mojibake text, very short text) | same text, status, method, review and fallback reasons for all 8 |
| MinerU OCR step (with a stand-in program, as MinerU is not installed on the test machine) | same result as 02_court/04 |
| `paths`, `table_io`, `state`, `llm` (fake vLLM server), `web` (local web server) | unit checks pass |

The raw documents in `data/` were not available for the check, so text
extraction was not re-run on the real corpus. Re-processing a sample of
real PDFs with the shared code and comparing the `clean_sha256` values
with the stored ones is the remaining check before switching 02_court/04
and the Commission processing notebooks.

## Behaviour that differs: read before replacing

Marked ⚠ in the tables below.

1. **Project root.** All notebooks get `paths.PROJECT_ROOT`, which no longer
   depends on the folder Jupyter starts in. 01_commission/09 had a
   hard-coded fallback `/home/edik/projects/eccjeu` and 01_commission/12
   accepted `/mnt/data`; on such machines set `ECCJEU_PROJECT_ROOT` instead.

2. **`safe_filename`.** Five versions existed. The shared one is
   01_commission/06's (`/` → `-`, spaces → `_`). 01/01, 01/12 and 02_court/03
   turned `/` into `_`, and 01/09 kept accented letters. Where file names
   must match files already downloaded, keep the local version or
   re-download; otherwise new files get different names.

3. **Text file names.** Two conventions: `decision.txt` (01_commission 07,
   10) and `pdf_decision.txt` (02_court/04): `paths.text_path_for(...,
   prefix_format=True)` gives the second. 01_commission 02 and 04 name text
   files after a document id or a given file name; keep those two lines
   local.

4. **`clean_text` meant two things.** In 01/01, 01/03 and 01/06 it squeezes a
   metadata cell onto one line → `table_io.clean_cell`. In 01/04, 01/07,
   01/10 and 02_court/04 (and `clean_text_readable` in 01/02) it cleans a
   whole document and keeps line breaks → `text_extraction.clean_document_text`.

5. **Empty cells.** `table_io.read_table` always returns `""` for empty cells
   and keeps strings like `NA` as text. 02_court/02's `read_manifest` did
   not set `keep_default_na=False`, so there empty cells and `NA` became
   NaN; code there that tests `.isna()` must test `== ""` instead.
   02_court's `clean_str` only trimmed; `table_io.clean_cell` also collapses
   inner whitespace, so use `first_nonempty(x)` where inner spacing matters.

6. **`parse_json_list`.** 01_commission/06's version flattens the registry's
   `{"items": [...]}` objects; that is registry-specific, keep it local.
   02_court/03's version is the shared one.

7. **Checkpoint field names.** `state.text_state_is_reusable` takes the field
   names as arguments: 01_commission 04 and 07 store `text_path` /
   `text_sha256` (pass `path_field="text_path", sha_field="text_sha256"`),
   01_commission 10 and 02_court/04 store `clean_file_path` / `clean_sha256`
   (the defaults). 01_commission 02, 04, 07 and 10 also compare
   `processing_version` (pass `version=PROCESSING_VERSION`); 02_court/04 did
   not. 01/02 also requires the Markdown file (`extra_path_fields=["markdown_path"]`).
   01/04 reused only `success`, the others also `review`: pass
   `ok_statuses=("success",)` there to keep that.

8. **01_commission/02 extraction.** Its extractors return text plus metadata
   and it also writes a Markdown copy. `text_extraction.extract_pdf` covers
   the text part; keep the Markdown writing local.

9. **Quality-check output.** `assess_text` returns two extra fields,
   `bad_encoding_markers` and `one_char_token_ratio` (01/02 and 01/07 had
   them, 02_court/04 did not). Nothing else changes.

10. **Excel export under pandas 3.** 03_matching/01 removes characters Excel
    cannot store from columns of type `object`. Under pandas 3 text columns
    have type `str`, so that step silently does nothing and the export can
    fail. `table_io.write_table` handles both pandas versions, and refuses
    cells over Excel's 32,767-character limit instead of letting Excel cut
    them.

11. **`decision_identifiers` (03_matching/04) → `identifiers.decision_keys`.**
    Identical on the current manifest. In edge cases the shared version,
    which is 03_matching/03's, differs: it reads number-first references
    (`3855/91/ECSC` → 1991, 3855), accepts the German, French and Dutch
    suffixes `EG`, `EEG`, `UE`, `CECA`, and does not guess two-digit years
    27–49. 03/04 read two-digit years 57–99 as 19xx and everything else as
    20xx. Using one function makes the CGS2004 comparison and the matching
    step read identifiers the same way. Keys are now
    `("decision", "1997:404")` instead of `("published", 1997, 404)`.

12. **`call_vllm`.** One signature for all notebooks: `call_vllm(client,
    config, system=..., user=..., max_tokens=..., json_schema=...)`,
    returning a dict (01_commission/05 returned a tuple). 03_matching/02's
    token budget that grows with the number of references stays in the
    notebook: compute `max_tokens` there and pass it in.

13. **Download headers.** `web.make_session()` sends the project's own
    User-Agent (`ZHAW-EU-Antitrust-Research/1.0`, as in 01_commission/01).
    02_court 02 and 03 sent a desktop-browser User-Agent; to keep that, pass
    it as `make_session(user_agent=...)`. Retries are off by default, as
    before.


The 01_commission notebooks were renumbered on 17 December 2026 (registry
first). In the notes above, numbers such as "01_commission/06" or "01/06"
use the **old** numbering:

| old | new |
|---|---|
| 01 download_com_legacy | 04 |
| 02 process_com_legacy | 05 |
| 03 download_dbcomp | 06 |
| 04 process_dbcomp | 07 |
| 05 classify_dbcomp | 08 |
| 06 download_com_registry | 01 |
| 07 process_com_registry | 02 |
| 08 classify_antitrust_registry | 03 |
| 09–14 | unchanged |

The headings below use the new file names.

## Progress

- [x] 01_commission/01, 02, 03 (registry) — rewritten on 17 December 2026 (see below)
- [x] 01_commission/04, 05 (legacy) — rewritten on 17 December 2026 (see below)
- [x] 01_commission/06, 07, 08 (DB-COMP) — rewritten on 17 December 2026 (see below)
- [x] 01_commission/09, 10 (decisions added from the CGS list) — rewritten on 17 December 2026 (see below)
- [x] 01_commission/11–14 (final manifest) — rewritten on 17 December 2026 (see below)
- [ ] all other notebooks

### Registry notebooks 01–03: what changed in their outputs

- **01:** `com_registry_cases.csv` gains `n_documents`, `n_urls`, `n_urls_downloaded`,
  `any_download`; documents and decisions gain `download_urls` (the links that worked);
  the workbook drops the `scope` and `review` sheets. Official Journal links from 2023 on
  that fail are retried at EUR-Lex's act-by-act address (`OJ:C_YYYYNNNNN`); in the June
  snapshot this concerns 56 links that all failed before. A logged download
  now supplies only download fields (before, it also overwrote document and decision
  IDs with the values of the earlier run). Otherwise byte-identical on the June snapshot.
- **02:** the text manifest gains `processing_version`; paths are stored as `data/...` (before `ec_cjeu/data/...`); logged results with
  either form are reused. Processing version 1.1 uses the language-independent checks;
  files whose earlier result depended on the encoding or fragmentation check are
  extracted again. The workbook drops the `review` sheet. MinerU's Markdown is kept in
  OCR text, as before.
- **03:** text hash computed afresh; `FORCE_RECLASSIFY` no longer empties the export;
  model errors appear in `classification_error`; new columns `is_commission_decision`,
  `in_study_scope` (was `include_candidate`), `text_selection`, `model_root`,
  `vllm_version`.

### Legacy notebooks 04–05: what changed

- **04, helpers:** paths (`COM_LEGACY`), CELEX normalisation (`identifiers`; identical
  results on all 437 CELEX values), download log (`state`), checksums and export
  (`table_io`), HTTP session (`web`). The parser, the entry IDs (`COMLEG_<year>_<hash>`),
  the file names and the document IDs are unchanged.
- **04, index pages:** a year page without the heading "Index of antitrust formal
  decisions" yields no entries and is marked `not_an_index_page` in `source_pages`
  (removes the two junk 1966 entries).
- **04, EUR-Lex 202:** up to three retries (5, 10, 20 s, or the server's Retry-After, at
  most 30 s). The 139 earlier failures were all 202.
- **04, placeholder pages:** HTML with under 1,000 characters of visible text is a failed
  attempt (`placeholder_page`), also when the file is already on disk; such files are
  left out of `documents` and listed in `logs/com_legacy/orphan_cached_documents.csv`.
  Expected: the 24 HTML files of 514 characters. Notebook 11's
  `check_514_character_html` flag should then no longer fire.
- **04, Official Journal links:** entries without CELEX but with series, issue, date and
  page get EUR-Lex OJ addresses (`uriserv:OJ.C_.1990.239.01.0002.01.ENG`, EN/DE x
  HTML/PDF), saved as `OJ_<S>_<YYYY>_<issue>_<page>_<LANG>.<fmt>`. About 7 entries qualify.
- **04, tables:** `records` gains `celex_as_published`, `source_line_index`,
  `source_text`; `source_pages` gains `final_url`, `html_title`, `sha256`,
  `file_size_bytes`, `retrieved_at_utc`, `http_status` (empty for pages cached before
  this was recorded); `download_failures` holds only attempts for current entries, and
  its `error` notes the 202 retries. All sheets and columns that notebook 11 reads stay.
- **05:** extraction through `text_extraction` with notebook 02's settings (identical to
  the old code on all samples with the old checks); OCR time limit 60 s per page, 30 min
  to 2 h (was 5 min). Processing version 2.1: results from 2.0 are reused unless the
  encoding or fragmentation check played a part (expected: the two TACA PDFs and any
  non-Latin texts). The raw SHA-256 is checked for every file before extraction.
- **05, outputs:** no Markdown copies any more (`data/processed/com_legacy/markdown/`
  can be deleted) and no `markdown_path` column; manifest gains `processing_version`
  and `related_source_entry_ids`; workbook sheets `documents` and `summary` (the
  `review` sheet is gone: filter `processing_status`). The log now appends one line per
  document instead of rewriting the file.

### DB-COMP notebooks 06–08: what changed

- **06, file names:** five DB-COMP file names are shared by 11 documents (e.g. the two
  Microsoft Teams cases, three Amazon entries). The old code saved the first and marked
  the others `already_present` with the same file, so 11 rows pointed at 5 PDFs. Shared
  names now get `__<first 12 characters of the URL's SHA-256>` (as notebook 07 already did
  for texts), and those 11 documents are downloaded again; all other files are reused.
  The old shared files (`38091-Eutilia-(Dec-2001).pdf`, `AT_40127_7486404_2661_5.pdf`,
  `AT_40522_8986595_2868_7.pdf`, `AT_40703_8990760_1533_5.pdf`, `AT_40721_7220.pdf`) are no
  longer used and can be deleted after the re-run.
- **06, provenance:** manifest gains `local_file_name`, `sha256`, `file_size_bytes`; the
  query is stored in `html/query.json` and the notebook stops if cached pages belong to
  another query; new `db_comp.xlsx` with `documents` and `search_pages` (page URL,
  SHA-256, size, retrieval time or, for old pages, file time, results per page).
- **06, failures:** a failed download no longer stops the notebook; it is listed and
  recorded in `download_error`.
- **06, helpers:** paths, session, downloads (`.part` file first), log and export from
  `00_util`. Parser unchanged. Metadata kept as displayed (`399904`, EMO's 1969 date),
  explained in the Markdown.
- **07:** shared extraction with notebook 02's settings (identical text, method and MinerU
  call to the old code on all sample PDFs). New `review` status: version 1.0 called every
  non-empty text `success`; its texts are checked again without re-extraction and marked
  `review` where they fail the checks (likely some of the 19 OCR texts and the one text
  where OCR failed). Version 1.0 results are extracted again only where a changed check
  alone moved a document to the next method (likely the 3 `encoding_corruption` ones).
  The PDF's SHA-256 is checked against notebook 06 before extraction (so 06 must be re-run
  first). Rows of documents not downloaded stay in the manifest (`not_downloaded`).
  Manifest gains `review_reason`, `processing_version`, `chars_per_page`; paths stored as
  `data/...`; new `db_comp_processing.xlsx` (`documents`, `summary`).
- **08:** uses notebook 03's classes, instructions (with "registry" replaced by "DB-COMP"),
  dates and derived columns (`is_commission_decision`, `in_study_scope`).
  `CLASSIFICATION_VERSION` 2.0-dbcomp, so all 837 documents are classified again. `include`
  is kept, now equal to `in_study_scope`, because notebook 11 reads it. Also: text SHA-256
  computed afresh; a result is exported only if it belongs to the current text and
  metadata (the old export took the latest result by URL alone); failed or unclassified
  rows get an empty class, `include` false and the reason in `classification_error`;
  review texts are classified too; new columns `document_date`, `decision_date`,
  `publication_date`, `publication_date_source` (`source_metadata` instead of
  `registry_metadata`), `processing_status`, `model_root`, `vllm_version`,
  `classified_at_utc`. Downstream: notebook 11's prefilter no longer sees
  `other_non_substantive` from DB-COMP (03's `other_document` is not prefiltered, as for
  the registry); notebook 14's rules workbook has single-label rules only for
  `rejection_of_complaint`, `press_release_or_memo` and `market_test_notice`, so other
  DB-COMP classes come out `UNMATCHED` (kept) until rules are added.

### CGS additions 09–10: what changed

- **09, context:** Markdown rewritten around the CGS list (`input/cgs_decisions_1964_2004.xlsx`,
  517 decisions 1964–2004): the 16 decisions are CGS decisions the three systematic sources
  did not provide and that could be found (14 under Article 90 EEC / 86 EC, 2 procedural
  under Regulation 17); decisions not found were left out, so the step adds decisions
  rather than closing every gap. `decision_label` is a preliminary CGS label.
- **09, CGS link:** each input row is linked to its CGS entry by date and title (new columns
  `cgs_int_id`, `cgs_case_name`, `cgs_formal_decision`, `cgs_article_of_law`; all 16 link,
  the Italian ports row to two entries, 418 and 419); rows without a CGS entry are printed.
- **09, input read as text:** `case_numbers_normalized` is now `511`, not `511.0`.
- **09, provenance:** new columns `retrieved_at_utc`, `file_modified_utc`,
  `validation_reason`; new `com_manual.xlsx` with `downloads` and `inputs` (SHA-256 and row
  count of the input table and the CGS list). Rows are sorted by number.
- **09, rows without URL:** still kept in the output as `missing_url` (unchanged behaviour).
- **09, code:** paths, reading, checksums and export from `00_util`; the Playwright download
  and the checks on EUR-Lex responses are unchanged.
- **10:** shared extraction with notebook 02's settings, processing version 1.1 (results of
  1.0 are reused unless a changed check alone decided them; none of the 16 is affected, so
  all are reused). The raw SHA-256 is checked before extraction; rows sorted 1, 2, ..., 16
  instead of 1, 10, 11, ...; new column `chars_per_page`; new `com_manual_processing.xlsx`
  (`documents`, `summary`). All columns notebook 11 joins on and reads stay (11's join
  replayed on the test outputs: 16 of 16 rows matched, no column missing).

### Final manifest 11–14: what changed

- **All four:** Markdown rewritten around the purpose (one row per Commission decision that
  could be challenged before the EU Courts, as the start of an appeal chain), the steps from
  documents to decisions, and the hand-made merge; paths from `00_util`.
- **11:** new column `source_key` in `files` and `prefilter_excluded` (the stable row ID
  `legacy:document:<id>`, `registry:file:<id>`, ..., which does not change when rows are
  added or removed, so hand-made merge numbers can be carried to a later version). Otherwise
  the workbook is identical: run on the current outputs of 01–10 it reproduces the existing
  `final_commission_file_manifest.xlsx` cell for cell. The obsolete
  `check_514_character_html` flag (placeholders are now dropped in 04) is gone; reading via
  `table_io.read_table`.
- **12:** prompt, schema, text selection and the reuse fingerprint unchanged, so all existing
  answers are reused (tested: the old log gives an identical workbook). Uses `llm`
  (`call_vllm`, `server_info`, `head_tail_snippet`) and `state`; model weights and vLLM
  version logged with new answers. `RUN_MODE=redo_all` no longer deletes the log; it asks
  again and the newest answer is used. Heading now says what the notebook does (reads
  identifiers to help merge); the file name is unchanged.
- **13:** two fixes. `download_status` priority now includes `already_present` (and
  `no_url_available`): before, a group with an `already_present` and a `failed` row was
  marked `failed`. `source_url` now keeps the URLs of `already_present` documents too. On the
  current merge workbook: 5 decisions change from failed/no_document to `already_present`,
  332 decisions gain URLs (decisions without any URL: 348 → 278).
- **14:** same rules and logic. New sheets `excluded` (every excluded row with
  `exclusion_reason` and `class_action`) and `summary`; prints labels without a rule and
  checks that kept decisions have extracted text (none without). With the 13 fix, 821
  decisions instead of 816 (the 5 above: Weir Shipping/Euro Africa, Contship, IFF, SNBB,
  Synthetic Turf); all 816 earlier decisions stay. `filtered_manifest` keeps its name and
  columns for `03_matching`.

### Court notebooks 02_court 01–04: what changed

Each was run next to the old version on the same input (the court searches and downloads
against stand-ins for InfoCuria built from the real `court_cases_discovered.xlsx`,
`court_cases.xlsx` and `court_documents.xlsx`; the text extraction on HTML, text and PDF
files including damaged ones). Outputs were identical unless stated.

- **01:** case numbers through `identifiers.parse_court_case_number` (all 57,413 real rows
  give the same parts and `internal_key`); workbook through `write_table`. Same workbook
  and search log.
- **02:** paths, `read_table`, `write_table` (CSV and xlsx), `append_jsonl` for the metadata
  log (records unchanged, written to disk at once). The unused download and joined-case
  settings left over from an earlier version were removed. Same three tables (CSV and
  xlsx) and log; only the wording of the "no reply hit matched" error differs. The
  notebook keeps its own `parse_case_number` (it also reads slash keys) and reads the
  45 GB log line by line (`state.read_jsonl` would load it whole).
- **03:** `read_table`, `make_session`, `polite_sleep`, `parse_json_list`,
  `ordered_unique`, `safe_filename`, `repo_path`, `write_jsonl`, `write_table`. Same table
  and the same downloaded files. Two differences: (1) the download log of an earlier run is
  now read (`read_table` reads JSONL; the old `read_manifest` read it as CSV, failed with
  "Error tokenizing data" and continued without it). On the machine where the files were
  downloaded nothing changes, because files on disk are recognised anyway; (2) a list of
  tried addresses longer than an Excel cell is shortened in the `.xlsx` copy only (the
  shared writer refuses such cells; the `.csv` keeps the full list).
- **04:** `text_extraction.extract_to_file` with `check_rules="latin"`, `state`
  (`load_latest`, `append_jsonl`, `text_state_is_reusable`), `text_path_for`. Same
  manifest, text files and log; a second run reuses every `success` and `review` result.

### Matching notebooks 03_matching 01–04: what changed

- **01:** `identifiers.find_commission_references`, `write_table` + `format_workbook`.
  Same two sheets on 300 documents built from real contexts (2,938 hits). Column widths
  are now set from the content.
- **02:** `llm.call_vllm` / `make_client` / `VLLMConfig.from_env`, `state.load_latest` /
  `append_jsonl`, `read_table`. Prompt, schema and `job_id` unchanged, so the existing log
  is reused. Same workbook and log with a stand-in model (including failed requests and
  answers with missing job_ids); timestamps are now to the second.
- **03:** `identifiers` (`keys_for_value` and the pair functions), `state`, `llm`. The
  Commission tables are still read with `pandas.read_excel` so dates stay dates. The
  fallbacks that silently used another file when an input was missing were removed (a
  missing input now stops the run). Same three sheets on the real inputs (rebuild mode:
  39,260 references) and with a stand-in model; the model-choice `job_id`s are unchanged.
- **04:** `identifiers.decision_keys` and `docket_keys`; the LaTeX writer was renamed
  `write_latex_table`. Run on the real `court_manifest_matches.xlsx` with
  `CGS2004_FILE=input/andrea_input.xlsx`: all nine sheets and both `.tex` tables identical
  (and equal to the earlier `andrea_coverage.tex`). With its default input,
  `input/cgs_decisions_1964_2004.xlsx`, the notebook stops (old and new alike): that file
  has `int_id` and `appealing_cases` instead of `case_id` and `court_case_linked`.

### Two corrections after the move (18 December 2026)

- **02_court/02, empty case columns.** `procLang`, `natureCode` and `ecli` were empty for
  every case: notebook 01's search leaves them empty, and the case list's columns took
  precedence over the metadata. They are now filled from InfoCuria's metadata (`ecli` is
  newly read from it); `subject_matter_text` (always empty) is dropped, the subject matter
  being in `subject_matter_en`. Only `court_cases` changes; re-run 02 with
  `SCRAPE_MODE = "rebuild_from_cache"`.
- **02_court/04, document ids.** The row number was appended to every `record_id` as soon as
  one id occurred twice (`id_85906__000001`), so every id, and every answer of
  03_matching/02 stored under it, depended on the order of the rows. It is now appended only
  to the ids that occur more than once. `code/02_court/convert_record_ids_once.py` renames
  the ids in the text log (02_court/04) and the classification log (03_matching/02,
  recomputing `job_id` and `document_group_id`), so earlier results are reused. Tested on a
  test run: all text results and all 6,528 successful classifications were reused unchanged.
  Order: run the script once, then 02_court/04, then 03_matching/01–03. The model choices of
  03_matching/03 are keyed by `court_ref_id`, the row order of 02's table; where documents of
  one procedure now sort differently, a few of those choices are made again.

### Changes to 00_util that affected notebooks moved later

- `text_extraction` now uses language-independent checks by default
  (`check_rules="unicode"`) and strips MinerU's Markdown (`mineru_strip_markdown=True`).
  02_court/04 now passes `check_rules="latin"` to keep its results identical.
- `state.append_jsonl` now starts a new line after a half-written one and writes to disk
  at once (as 01_commission/03 did).

## Planned changes (recorded 23 December 2026, not yet made)

These changes are agreed in principle but not implemented. Each entry lists what changes, where, what has to be re-run and which text has to follow.

### P1. Download `ARRET_NP` documents (02_court)

**Status:** implemented 23 December 2026 in `02_court/02` (code and Markdown), `02_court/03` (Markdown) and `README.md`, together with the re-request of procedures that are open or whose closing date changed (`REFRESH_CHANGED_CASES`). **Still to confirm:** on InfoCuria, from two or three documents, that `ARRET_NP` denotes judgments not published in the European Court Reports.

**Why.** The document table lists 7,343 documents coded `ARRET_NP` that are not downloaded. If they are judgments, excluding them contradicts the stated design (judgments are included, orders are not), and some challenges of Commission decisions lose their link to the judgment that decided them.

**Code.**
- `02_court/02_build_court_document_collection.ipynb`, Section 1: add `ARRET_NP` to the document types marked `relevance_flag = True`. No other code changes; 03 and 04 process whatever 02 marks.

**Re-run.**
- `02_court/02` (`rebuild_from_cache`, no requests), `02_court/03` (downloads only the new documents), `02_court/04` (extracts only the new texts).
- `03_matching/01` (regex over all texts), `03_matching/02` (classifies only the new identifiers; needs vLLM), `03_matching/03` and `04`.

**Text.**
- `02_court/02`, Section 1: add a row for `ARRET_NP` to the table of downloaded types and remove it from the list of types not downloaded.
- `02_court/03`, introduction: the list of downloaded types.
- `README.md`: the design-choice bullet "Judgments only" and the corresponding known limitation; the court-side figures.

### P2. One form of text extraction for all sources

**Status:** planned. **Goal:** every text in the dataset, Commission and court, is produced by the same method with the same settings, so that texts from different sources are directly comparable.

**Current differences.**

| | Commission notebooks 02, 05, 07, 10 | `02_court/04` |
|---|---|---|
| OCR output (MinerU) | kept as Markdown (`mineru_strip_markdown=False`) | converted to plain text (`mineru_strip_markdown=True`) |
| Encoding and fragmentation checks | current rules (`check_rules="unicode"`) | earlier rules (`check_rules="latin"`) |

The difference concerns only texts obtained by OCR (281 Commission texts: 261 registry, 19 DB-COMP, 1 historical index; 134 court texts) and the decision whether a text needs the next method; HTML and PDF text layers are extracted identically.

**Target.** Plain text and the current check rules everywhere: `mineru_strip_markdown=True` and `check_rules="unicode"` (the default) in all five notebooks.

**Code and data.**
- Commission notebooks 02, 05, 07 and 10: set `mineru_strip_markdown=True`; raise `PROCESSING_VERSION` (02, 07, 10: `1.2`; 05: `2.2`) so that the setting is recorded.
- The 281 existing Commission OCR texts are converted to plain text with `text_extraction.markdown_to_plain_text` by a one-off script, which also updates their `text_sha256` in the processing logs; the alternative, running MinerU again on these files, costs several hours of OCR and gives the same result.
- `02_court/04`: remove `check_rules="latin"`. Existing court texts are reused unchanged unless the rules would have decided differently: a one-off check applies both rule sets to the existing court texts and lists those whose outcome (accepted, next method, `review`) differs; only these are extracted again. Few are expected, since the rules differ only for Greek or Cyrillic text and for Portuguese words containing "Ã".

**Re-run.**
- Commission: 02, 05, 07, 10 (texts reused or converted), then 03 and 08 (they classify again the texts whose `text_sha256` changed), 11, 12.
- Court: `02_court/04`, then `03_matching/01` and `02` for the texts that changed.

**Text.**
- `02_court/04`, Section 1: remove the sentence on the retained earlier rules.
- Commission notebooks 02, 05, 07, 10: the sentence on MinerU's output (Markdown kept) becomes "converted to plain text".
- `00_util/text_extraction.py` docstring and `README.md`: one extraction method for all sources.

### P3. Smaller items

- `.gitattributes` with `*.json -text` and `*.csv -text`, so that Git does not change line endings of data files; the README then states the checksum of the registry snapshot as downloaded (`6dd7717b…3742`, not the checksum of the Windows checkout).
- `.gitignore`: add `.ipynb_checkpoints/` and `__pycache__/`.
- Remove stale files that no notebook writes any more (`output/court_regex/andrea_*`, `output/final_manifest/*before_migration*`, `final_commission_manifest_processed.xlsx`, `output/com_registry/archive/`, the earlier working copies in `input/`).
- `02_court/convert_record_ids_once.py`: delete after it has been run on the existing logs, or keep it with a note here.

### P4. The dataset tables in a top-level folder

**Status:** planned. **Why.** The results of the pipeline are spread over intermediate files: the decision-level court links are a sheet named `commission_merge_input` in `output/court_regex/`, and no table describes the court side at the level of the court case. The published dataset needs a small set of final tables with stable identifiers, in one place, documented column by column.

**New folder** `dataset/` at the top level of the repository, next to `input/`, `output/` and `code/`. Every table is written as `.csv` (for reuse) and `.xlsx` (for reading).

**Order of construction.** The Commission table is built first; the court table is derived from it, so that both describe exactly the same set of links.

1. **`commission_decisions`**, one row per Commission decision in the final selection (notebook 14): identifiers (decision id, case numbers, CELEX, published reference), date, title, parties, type; the court cases that directly challenge it (and joined cases), the court cases that cite it, unresolved challenges; their counts; `direct_appeal_flag` and `citation_flag`.
2. **`links`**, one row per court case × Commission decision × relation, taken from the decision table of step 1: relation (`direct_appeal`, `direct_appeal_joined`, `citation`, `unresolved_direct_appeal`), the court document and the reference as written, how the decision was identified (unique match, resolved by the model), the model's reason and quotation.
3. **`court_cases`**, one row per court case (`affId`) in the case table of 02_court (52,207 cases, from 57,413 procedures), with the links of step 2 added; the procedures of a case (for example `T-41/96` and the interim-measures procedure `T-41/96 R`) are combined, and their published case numbers listed:
   - `references_found_count`: identifiers of Commission decisions found in its judgments, qualified or not;
   - `direct_appeal_count` and `direct_appeal_flag`: Commission decisions of the dataset it directly challenges;
   - `citation_count` and `citation_flag`: Commission decisions of the dataset it cites;
   - counts of references classified as unclear or not matched to a decision of the dataset;
   - the challenged and cited decisions (decision ids and case numbers);
   - appeals to and from the case (from `court_appeals`), `proceeding_id` for joined cases.
4. **`references`**, one row per identifier found in a court document by 03_matching/01, also those that did not qualify, with classification and matching status: the basis of the counts in `court_cases`.
5. Optional **`appeal_chains`**: Commission decision → direct challenge → appeal(s) to the Court of Justice, assembled from `links` and `court_appeals`.
6. **`data_dictionary`**: description, type and origin of every column of the tables above.

**Decisions (23 December 2026).**
- **Court case level:** one row per `affId`. Joined cases have different `affId`s and keep their own rows; they share `proceeding_id`.
- **Only decisions of the final selection count.** A reference that matches a Commission document outside notebook 14's selection is not a citation or challenge in `commission_decisions`, `links` or `court_cases`; it stays in `references` with its status.
- **CGS is validation, not part of the dataset tables.** It covers decisions up to 2004 only. The comparison (03_matching/04) is reported as two separate analyses:
  1. **Completeness:** how many CGS decisions are missing from the dataset, and how many decisions of the dataset up to 2004 are missing from CGS.
  2. **Accuracy of the direct appeals:** for the decisions in both, how far the dataset's direct appeals agree with the court cases recorded by CGS (exact, partial, none, both empty), and from these, precision and recall with CGS as the reference.

  The changes to 03_matching/04 are listed under P6.

**Code.** A new notebook that only reads existing outputs and writes `dataset/`: `03_matching/05_build_dataset.ipynb` (or a new `code/04_dataset/`). No new requests and no model calls.

**Also.** `04_citation_network/` holds older working notebooks and is not part of the pipeline; remove it or move it out of the repository before publication.

**Text.** A notebook introduction like the others; in `README.md`, the section *Data records* describes `dataset/` table by table, and the pipeline overview ends with the new step.

### P6. The CGS comparison as two analyses (03_matching/04)

**Status:** planned. **What exists.** 03_matching/04 already matches CGS decisions to the dataset (`decision_crosswalk`), counts matched, unmatched and ambiguous CGS decisions and the dataset's decisions up to 2004 without a CGS counterpart (`coverage_summary`), and classifies the agreement of the court cases per decision (`appeal_comparison`, `appeal_summary`). Precision and recall are computed only on the optional verified sample (`input/cgs2004_appeal_review.csv`), not against CGS.

**Changes.**
- **Completeness:** one table with both directions: CGS decisions found / not found / ambiguous in the dataset, and decisions of the dataset adopted up to 2004 found / not found in CGS, each with the list of unmatched decisions for inspection. The counts exist; the table is reorganised under this heading.
- **Accuracy of the direct appeals:** for decisions in both sources, the agreement categories as now, plus precision and recall of the dataset's direct appeals with CGS as the reference, at two levels: per decision (appealed or not) and per court case (each CGS court case found or not, each dataset court case confirmed or not). Unresolved dataset links and unreadable CGS entries stay excluded, as now.
- Only decisions of notebook 14's selection take part (as in P4).
- Markdown of 04, the two `.tex` tables and the README's *Technical validation* use the two headings *Completeness* and *Accuracy of the direct appeals*.

**Note.** CGS is itself hand-coded and may contain errors; disagreements are listed in `review_queue` so that the accuracy figures can be qualified by checked cases.

### P5. Full run from a clean state

**Status:** required before publication. All outputs are produced by the final code in one pass, in this order:

1. `01_commission/01`–`12` (registry, historical index, DB-COMP, manual additions, combined table, identifiers).
2. Manual step: carry the `candidate_to_merge` groups over to the new output of 12 and review new rows (`input/final_commission_merge_input.xlsx`).
3. `01_commission/13`–`14`.
4. `02_court/01`–`02` (`rebuild_from_cache`), `02_court/03`, `convert_record_ids_once.py` (once, on the existing logs), `02_court/04`.
5. `03_matching/01`–`04`, then the dataset step (P4).
6. Update every figure in `README.md` and the notebooks' Markdown from the outputs of this run.

P1 and P2 are implemented before this run if they are to be part of the published version; otherwise they are listed as limitations.

### P7. Decision features from cartelex (questions for Nicole Bellert)

**Status:** open; recorded 23 December 2026. The paper's feature section (Methods 2.17–2.20, Tables 6 and 11) now follows N.B.'s draft in `overleaf/archive_v2.tex`. Before the comparison with CGS:

- **Independence from CGS:** which cartelex facts read the `human_index_*` and `book_*` inputs? If they carry CGS values, they are excluded for every feature compared with CGS; otherwise the comparison measures copying rather than extraction.
- **Scope:** do the 816 rows of the cartelex manifest cover all antitrust decisions of notebook 14's selection or cartel decisions only? Are features of decisions adopted after 2004 released (without validation) or only those up to 2004?
- **Features:** are features without a CGS counterpart (NACE, OECD sector, treaty, horizontal sub-category, cartel period, leniency applicants) released?
- **Values for the paper:** cartelex version and Zenodo record, production generation model, translation model, column for the decision date, method for the investigation period, source for the Director-General.

## Per notebook

#### 01_commission/01_download_com_registry.ipynb  (10 functions, ~113 lines)

| local function | shared replacement |
|---|---|
| `append_download_event` | `state.append_jsonl` |
| `clean_text` | `table_io.clean_cell` |
| `find_project_root` | `paths.PROJECT_ROOT` |
| `json_safe` | `table_io.json_safe` |
| `parse_json_list` | `table_io.parse_json_list ⚠` |
| `repo_relative` | `paths.repo_path` |
| `safe_filename` | `paths.safe_filename ⚠` |
| `sha256_file` | `table_io.sha256_file` |
| `state_is_reusable` | `state.text_state_is_reusable / file_state_is_reusable / record_matches` |
| `utc_now_iso` | `table_io.utc_now_iso` |

#### 01_commission/02_process_com_registry.ipynb  (31 functions, ~1282 lines)

| local function | shared replacement |
|---|---|
| `append_processing_state` | `state.append_jsonl` |
| `assess_text` | `text_extraction.assess_text` |
| `clean_text` | `text_extraction.clean_document_text` |
| `count_bad_encoding_markers` | `text_extraction.count_bad_encoding_markers` |
| `decode_bytes_smart` | `text_extraction.decode_bytes` |
| `decode_issue_count` | `text_extraction.decode_issue_count` |
| `expected_text_name` | `paths.text_path_for` |
| `expected_text_path` | `paths.text_path_for ⚠` |
| `extract_declared_html_encoding` | `text_extraction.decode_bytes` |
| `extract_pdf_mineru` | `text_extraction.extract_pdf_mineru` |
| `extract_pdf_pdftotext` | `text_extraction.extract_pdf_pdftotext` |
| `extract_pdf_pymupdf` | `text_extraction.extract_pdf_pymupdf` |
| `extract_text_from_html` | `text_extraction.extract_text_from_html` |
| `extract_text_from_plain` | `text_extraction.extract_text_from_plain` |
| `find_mineru_text` | `text_extraction.extract_pdf_mineru` |
| `find_project_root` | `paths.PROJECT_ROOT` |
| `json_safe` | `table_io.json_safe` |
| `load_processing_state` | `state.load_latest` |
| `normalize_unicode` | `text_extraction.normalize_unicode` |
| `one_char_token_ratio` | `text_extraction.one_char_token_ratio` |
| `process_file` | `text_extraction.extract_to_file (+ notebook column names)` |
| `process_non_pdf` | `text_extraction.extract_non_pdf` |
| `process_pdf` | `text_extraction.extract_pdf` |
| `read_manifest` | `table_io.read_table` |
| `repo_path` | `paths.repo_path` |
| `resolve_repo_path` | `paths.resolve_repo_path` |
| `run_mineru` | `text_extraction.extract_pdf_mineru` |
| `sha256_file` | `table_io.sha256_file` |
| `state_is_reusable` | `state.text_state_is_reusable / file_state_is_reusable / record_matches` |
| `try_pdf_extractor` | `text_extraction.extract_pdf` |
| `utc_now_iso` | `table_io.utc_now_iso` |

#### 01_commission/03_classify_antitrust_registry.ipynb  (10 functions, ~171 lines)

| local function | shared replacement |
|---|---|
| `append_classification_state` | `state.append_jsonl` |
| `call_vllm` | `llm.call_vllm` |
| `extract_json_object` | `llm.extract_json_object` |
| `find_project_root` | `paths.PROJECT_ROOT` |
| `load_classification_state` | `state.load_latest` |
| `read_manifest` | `table_io.read_table` |
| `read_text_for_llm` | `llm.read_text_for_llm + head_tail_snippet` |
| `resolve_repo_path` | `paths.resolve_repo_path` |
| `state_is_reusable` | `state.text_state_is_reusable / file_state_is_reusable / record_matches` |
| `utc_now_iso` | `table_io.utc_now_iso` |

#### 01_commission/04_download_com_legacy.ipynb  (10 functions, ~69 lines)

| local function | shared replacement |
|---|---|
| `append_jsonl_row` | `state.append_jsonl` |
| `clean_text` | `table_io.clean_cell` |
| `complete_celex` | `identifiers.complete_celex` |
| `dedupe_keep_order` | `table_io.ordered_unique` |
| `find_project_root` | `paths.PROJECT_ROOT` |
| `normalize_celex` | `identifiers.normalize_celex` |
| `repo_relative` | `paths.repo_path` |
| `safe_filename` | `paths.safe_filename ⚠` |
| `sha256_file` | `table_io.sha256_file` |
| `utc_now_iso` | `table_io.utc_now_iso` |

#### 01_commission/05_process_com_legacy.ipynb  (26 functions, ~624 lines)

| local function | shared replacement |
|---|---|
| `assess_text` | `text_extraction.assess_text` |
| `clean_text_readable` | `text_extraction.clean_document_text` |
| `count_bad_encoding_markers` | `text_extraction.count_bad_encoding_markers` |
| `decode_bytes_smart` | `text_extraction.decode_bytes` |
| `decode_issue_count` | `text_extraction.decode_issue_count` |
| `expected_text_path` | `paths.text_path_for ⚠` |
| `extract_declared_html_encoding` | `text_extraction.decode_bytes` |
| `extract_pdf_mineru` | `text_extraction.extract_pdf_mineru` |
| `extract_pdf_pdftotext` | `text_extraction.extract_pdf_pdftotext` |
| `extract_pdf_pymupdf` | `text_extraction.extract_pdf_pymupdf` |
| `extract_text_from_html` | `text_extraction.extract_text_from_html` |
| `extract_text_from_plain` | `text_extraction.extract_text_from_plain` |
| `find_mineru_text` | `text_extraction.extract_pdf_mineru` |
| `find_project_root` | `paths.PROJECT_ROOT` |
| `json_safe` | `table_io.json_safe` |
| `load_processing_state` | `state.load_latest` |
| `normalize_unicode` | `text_extraction.normalize_unicode` |
| `one_char_token_ratio` | `text_extraction.one_char_token_ratio` |
| `process_non_pdf` | `text_extraction.extract_non_pdf` |
| `process_pdf` | `text_extraction.extract_pdf` |
| `repo_relative` | `paths.repo_path` |
| `run_mineru` | `text_extraction.extract_pdf_mineru` |
| `sha256_file` | `table_io.sha256_file` |
| `state_is_reusable` | `state.text_state_is_reusable / file_state_is_reusable / record_matches` |
| `try_extractor` | `text_extraction.extract_pdf` |
| `utc_now_iso` | `table_io.utc_now_iso` |

#### 01_commission/06_download_dbcomp.ipynb  (2 functions, ~16 lines)

| local function | shared replacement |
|---|---|
| `clean_text` | `table_io.clean_cell` |
| `find_project_root` | `paths.PROJECT_ROOT` |

#### 01_commission/07_process_dbcomp.ipynb  (23 functions, ~493 lines)

| local function | shared replacement |
|---|---|
| `append_processing_state` | `state.append_jsonl` |
| `assess_text` | `text_extraction.assess_text` |
| `clean_text` | `text_extraction.clean_document_text` |
| `count_bad_encoding_markers` | `text_extraction.count_bad_encoding_markers` |
| `expected_text_path` | `paths.text_path_for ⚠` |
| `extract_pdf_mineru` | `text_extraction.extract_pdf_mineru` |
| `extract_pdf_pdftotext` | `text_extraction.extract_pdf_pdftotext` |
| `extract_pdf_pymupdf` | `text_extraction.extract_pdf_pymupdf` |
| `find_mineru_text` | `text_extraction.extract_pdf_mineru` |
| `find_project_root` | `paths.PROJECT_ROOT` |
| `json_safe` | `table_io.json_safe` |
| `load_processing_state` | `state.load_latest` |
| `normalize_unicode` | `text_extraction.normalize_unicode` |
| `one_char_token_ratio` | `text_extraction.one_char_token_ratio` |
| `process_pdf` | `text_extraction.extract_pdf` |
| `read_manifest` | `table_io.read_table` |
| `repo_path` | `paths.repo_path` |
| `resolve_manifest_path` | `paths.resolve_repo_path` |
| `run_mineru` | `text_extraction.extract_pdf_mineru` |
| `sha256_file` | `table_io.sha256_file` |
| `state_is_reusable` | `state.text_state_is_reusable / file_state_is_reusable / record_matches` |
| `try_extractor` | `text_extraction.extract_pdf` |
| `utc_now_iso` | `table_io.utc_now_iso` |

#### 01_commission/08_classify_dbcomp.ipynb  (10 functions, ~168 lines)

| local function | shared replacement |
|---|---|
| `append_classification_state` | `state.append_jsonl` |
| `call_vllm` | `llm.call_vllm` |
| `extract_json_object` | `llm.extract_json_object` |
| `find_project_root` | `paths.PROJECT_ROOT` |
| `load_classification_state` | `state.load_latest` |
| `read_manifest` | `table_io.read_table` |
| `read_text_for_llm` | `llm.read_text_for_llm + head_tail_snippet` |
| `resolve_repo_path` | `paths.resolve_repo_path` |
| `state_is_reusable` | `state.text_state_is_reusable / file_state_is_reusable / record_matches` |
| `utc_now_iso` | `table_io.utc_now_iso` |

#### 01_commission/09_download_com_manual.ipynb  (5 functions, ~45 lines)

| local function | shared replacement |
|---|---|
| `clean_value` | `table_io.clean_cell` |
| `find_project_root` | `paths.PROJECT_ROOT` |
| `repo_relative` | `paths.repo_path` |
| `safe_filename` | `paths.safe_filename ⚠` |
| `sha256_file` | `table_io.sha256_file` |

#### 01_commission/10_process_com_manual.ipynb  (33 functions, ~1325 lines)

| local function | shared replacement |
|---|---|
| `append_processing_state` | `state.append_jsonl` |
| `as_bool` | `table_io.as_bool` |
| `assess_text` | `text_extraction.assess_text` |
| `clean_text` | `text_extraction.clean_document_text` |
| `count_bad_encoding_markers` | `text_extraction.count_bad_encoding_markers` |
| `decode_bytes_smart` | `text_extraction.decode_bytes` |
| `decode_issue_count` | `text_extraction.decode_issue_count` |
| `expected_text_name` | `paths.text_path_for` |
| `expected_text_path` | `paths.text_path_for ⚠` |
| `extract_declared_html_encoding` | `text_extraction.decode_bytes` |
| `extract_pdf_mineru` | `text_extraction.extract_pdf_mineru` |
| `extract_pdf_pdftotext` | `text_extraction.extract_pdf_pdftotext` |
| `extract_pdf_pymupdf` | `text_extraction.extract_pdf_pymupdf` |
| `extract_text_from_html` | `text_extraction.extract_text_from_html` |
| `extract_text_from_plain` | `text_extraction.extract_text_from_plain` |
| `find_mineru_text` | `text_extraction.extract_pdf_mineru` |
| `find_project_root` | `paths.PROJECT_ROOT` |
| `json_safe` | `table_io.json_safe` |
| `load_processing_state` | `state.load_latest` |
| `markdown_to_plain_text` | `text_extraction.markdown_to_plain_text` |
| `normalize_unicode` | `text_extraction.normalize_unicode` |
| `one_char_token_ratio` | `text_extraction.one_char_token_ratio` |
| `process_file` | `text_extraction.extract_to_file (+ notebook column names)` |
| `process_non_pdf` | `text_extraction.extract_non_pdf` |
| `process_pdf` | `text_extraction.extract_pdf` |
| `read_manifest` | `table_io.read_table` |
| `repo_path` | `paths.repo_path` |
| `resolve_repo_path` | `paths.resolve_repo_path` |
| `run_mineru` | `text_extraction.extract_pdf_mineru` |
| `sha256_file` | `table_io.sha256_file` |
| `state_is_reusable` | `state.text_state_is_reusable / file_state_is_reusable / record_matches` |
| `try_pdf_extractor` | `text_extraction.extract_pdf` |
| `utc_now_iso` | `table_io.utc_now_iso` |

#### 01_commission/11_prepare_final_manifest.ipynb  (1 functions, ~6 lines)

| local function | shared replacement |
|---|---|
| `project_root` | `paths.PROJECT_ROOT` |

#### 01_commission/12_classify_final_manifest.ipynb  (11 functions, ~127 lines)

| local function | shared replacement |
|---|---|
| `append_jsonl_record` | `state.append_jsonl` |
| `call_vllm` | `llm.call_vllm` |
| `clean_scalar` | `table_io.clean_cell` |
| `extract_json_object` | `llm.extract_json_object` |
| `find_project_root` | `paths.PROJECT_ROOT` |
| `latest_checkpoint_records` | `state.latest_by_key(order_by=...)` |
| `load_jsonl_records` | `state.read_jsonl` |
| `ordered_unique` | `table_io.ordered_unique` |
| `resolve_manifest_path` | `paths.resolve_repo_path` |
| `safe_filename` | `paths.safe_filename ⚠` |
| `utc_now_iso` | `table_io.utc_now_iso` |

#### 01_commission/13_merge_final_manifest.ipynb  (1 functions, ~9 lines)

| local function | shared replacement |
|---|---|
| `project_root` | `paths.PROJECT_ROOT` |

#### 01_commission/14_filter_relevant_manifest.ipynb  (1 functions, ~6 lines)

| local function | shared replacement |
|---|---|
| `project_root` | `paths.PROJECT_ROOT` |

#### 02_court/01_build_court_case_collection.ipynb  (7 functions, ~115 lines)

| local function | shared replacement |
|---|---|
| `clean_case_number` | `identifiers.parse_court_case_number` |
| `find_project_root` | `paths.PROJECT_ROOT` |
| `first_nonempty` | `table_io.first_nonempty` |
| `make_internal_key` | `identifiers.court_internal_key` |
| `normalize_suffix` | `identifiers.normalize_court_suffix` |
| `normalize_year` | `identifiers.expand_year` |
| `polite_sleep` | `web.polite_sleep` |

#### 02_court/02_build_court_document_collection.ipynb  (6 functions, ~49 lines)

| local function | shared replacement |
|---|---|
| `clean_str` | `table_io.first_nonempty / clean_cell ⚠` |
| `find_project_root` | `paths.PROJECT_ROOT` |
| `first_nonempty` | `table_io.first_nonempty` |
| `normalize_whitespace` | `table_io.clean_cell` |
| `read_manifest` | `table_io.read_table` |
| `save_table` | `table_io.write_table` |

#### 02_court/03_download_court_documents.ipynb  (10 functions, ~77 lines)

| local function | shared replacement |
|---|---|
| `clean_str` | `table_io.first_nonempty / clean_cell ⚠` |
| `find_project_root` | `paths.PROJECT_ROOT` |
| `first_nonempty` | `table_io.first_nonempty` |
| `get_download_session` | `web.make_session` |
| `ordered_unique` | `table_io.ordered_unique` |
| `parse_json_list` | `table_io.parse_json_list ⚠` |
| `polite_sleep` | `web.polite_sleep` |
| `read_manifest` | `table_io.read_table` |
| `repo_path` | `paths.repo_path` |
| `safe_filename` | `paths.safe_filename ⚠` |

#### 02_court/04_process_court_documents.ipynb  (33 functions, ~1259 lines)

| local function | shared replacement |
|---|---|
| `append_processing_state` | `state.append_jsonl` |
| `as_bool` | `table_io.as_bool` |
| `assess_text` | `text_extraction.assess_text` |
| `clean_text` | `text_extraction.clean_document_text` |
| `count_bad_encoding_markers` | `text_extraction.count_bad_encoding_markers` |
| `decode_bytes_smart` | `text_extraction.decode_bytes` |
| `decode_issue_count` | `text_extraction.decode_issue_count` |
| `expected_text_name` | `paths.text_path_for` |
| `expected_text_path` | `paths.text_path_for ⚠` |
| `extract_declared_html_encoding` | `text_extraction.decode_bytes` |
| `extract_pdf_mineru` | `text_extraction.extract_pdf_mineru` |
| `extract_pdf_pdftotext` | `text_extraction.extract_pdf_pdftotext` |
| `extract_pdf_pymupdf` | `text_extraction.extract_pdf_pymupdf` |
| `extract_text_from_html` | `text_extraction.extract_text_from_html` |
| `extract_text_from_plain` | `text_extraction.extract_text_from_plain` |
| `find_mineru_text` | `text_extraction.extract_pdf_mineru` |
| `find_project_root` | `paths.PROJECT_ROOT` |
| `json_safe` | `table_io.json_safe` |
| `load_processing_state` | `state.load_latest` |
| `markdown_to_plain_text` | `text_extraction.markdown_to_plain_text` |
| `normalize_unicode` | `text_extraction.normalize_unicode` |
| `one_char_token_ratio` | `text_extraction.one_char_token_ratio` |
| `process_file` | `text_extraction.extract_to_file (+ notebook column names)` |
| `process_non_pdf` | `text_extraction.extract_non_pdf` |
| `process_pdf` | `text_extraction.extract_pdf` |
| `read_manifest` | `table_io.read_table` |
| `repo_path` | `paths.repo_path` |
| `resolve_repo_path` | `paths.resolve_repo_path` |
| `run_mineru` | `text_extraction.extract_pdf_mineru` |
| `sha256_file` | `table_io.sha256_file` |
| `state_is_reusable` | `state.text_state_is_reusable / file_state_is_reusable / record_matches` |
| `try_pdf_extractor` | `text_extraction.extract_pdf` |
| `utc_now_iso` | `table_io.utc_now_iso` |

#### 03_matching/01_court_decision_regex.ipynb  (9 functions, ~108 lines)

| local function | shared replacement |
|---|---|
| `find_project_root` | `paths.PROJECT_ROOT` |
| `normalize_case_simple` | `identifiers.normalize_case_simple` |
| `normalize_case_subseries` | `identifiers.normalize_case_subseries` |
| `normalize_celex` | `identifiers.normalize_celex_match` |
| `normalize_oj_reference` | `identifiers.normalize_oj_reference` |
| `repo_path` | `paths.repo_path` |
| `resolve_repo_path` | `paths.resolve_repo_path` |
| `sanitize_excel_text` | `table_io.sanitize_for_excel` |
| `scan_text` | `identifiers.find_commission_references` |

#### 03_matching/02_classify_relationship_direct_appeals.ipynb  (6 functions, ~102 lines)

| local function | shared replacement |
|---|---|
| `append_jsonl` | `state.append_jsonl` |
| `call_vllm` | `llm.call_vllm` |
| `find_project_root` | `paths.PROJECT_ROOT` |
| `load_latest_checkpoint` | `state.load_latest` |
| `resolve_repo_path` | `paths.resolve_repo_path` |
| `utc_now_iso` | `table_io.utc_now_iso` |

#### 03_matching/03_match_to_manifest.ipynb  (7 functions, ~49 lines)

| local function | shared replacement |
|---|---|
| `case_keys` | `identifiers.case_keys` |
| `celex_pairs` | `identifiers.celex_pairs` |
| `formal_pairs` | `identifiers.formal_pairs` |
| `keys_for_field` | `identifiers.keys_for_value` |
| `published_pairs` | `identifiers.published_pairs` |
| `split_aliases` | `identifiers.split_aliases` |
| `textval` | `table_io.first_nonempty` |

#### 03_matching/04_compare_cgs2004_to_manifest.ipynb  (3 functions, ~29 lines)

| local function | shared replacement |
|---|---|
| `decision_identifiers` | `identifiers.decision_keys ⚠` |
| `dockets` | `identifiers.docket_keys` |
| `text` | `table_io.first_nonempty` |

