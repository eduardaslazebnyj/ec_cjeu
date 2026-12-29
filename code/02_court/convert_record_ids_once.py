"""One-time conversion of the court document ids in the logs (December 2026).

Until December 2026, 02_court/04 appended the row number to every document id once any
id occurred twice (`id_85906__000001`). It now appends it only to the ids that occur more
than once. This script renames the ids in the two logs that are keyed by them, so that the
existing results are reused instead of computed again:

- logs/court_infocuria/processing_state.jsonl   (02_court/04, text extraction)
- logs/court_regex/direct_appeals_classification.jsonl   (03_matching/02; its job_id and
  document_group_id are computed from the id and are recomputed here)

Run it once, from the project folder, before re-running 02_court/04:

    python code/02_court/convert_record_ids_once.py

Which ids occur more than once is read from the current
output/court_infocuria/court_clean_file_manifest.xlsx. That file may have been written
by the old 02_court/04 (ids with row numbers) or, if 02_court/04 has already been re-run,
by the new one (ids without row numbers, except those that occur more than once); both
are handled.
Each log is copied to <name>.before_id_change first. Ids that are already in the new form
are left alone, so running the script twice changes nothing. Delete the script and the
copies once the re-run has worked.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "00_util"))
from paths import COURT_INFOCURIA, COURT_REGEX  # noqa: E402
from state import read_jsonl  # noqa: E402
from table_io import read_table  # noqa: E402

OLD_ID = re.compile(r"^(?P<base>.+)__\d{6}$")
MANIFEST = COURT_INFOCURIA.output / "court_clean_file_manifest.xlsx"
TEXT_LOG = COURT_INFOCURIA.logs / "processing_state.jsonl"
CLASSIFICATION_LOG = COURT_REGEX.logs / "direct_appeals_classification.jsonl"


def old_ids_in(path: Path) -> list[str]:
    return [str(r.get("record_id", "")) for r in read_jsonl(path)] if path.exists() else []


# The ids of the last run of 02_court/04.
if MANIFEST.exists():
    all_old_ids = read_table(MANIFEST, required_columns={"record_id"})["record_id"].astype(str).tolist()
else:
    all_old_ids = old_ids_in(TEXT_LOG)
manifest_ids = set(all_old_ids)
# Old format: (nearly) every id carries a row number. New format: only repeated ids do.
manifest_is_old = sum(bool(OLD_ID.match(i)) for i in manifest_ids) > len(manifest_ids) / 2
base_counts = Counter(m.group("base") for i in manifest_ids if (m := OLD_ID.match(i)))


def new_id(old: str) -> str:
    m = OLD_ID.match(old)
    if not m:
        return old  # already in the new form
    if manifest_is_old:
        # Shorten the ids whose base occurs once among the documents.
        return m.group("base") if base_counts.get(m.group("base"), 0) == 1 else old
    # The manifest already has the new ids: shorten wherever the short id exists there.
    if old in manifest_ids:
        return old
    return m.group("base") if m.group("base") in manifest_ids else old


def rewrite(path: Path, convert) -> None:
    if not path.exists():
        print(f"Not found, skipped: {path}")
        return
    backup = path.with_name(path.name + ".before_id_change")
    if not backup.exists():
        shutil.copy2(path, backup)
    records = read_jsonl(path)
    changed = 0
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            before = record.get("record_id")
            convert(record)
            changed += record.get("record_id") != before
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    tmp.replace(path)
    print(f"{path.name}: {len(records):,} records, {changed:,} ids renamed (copy: {backup.name})")


def convert_text_record(record: dict) -> None:
    record["record_id"] = new_id(str(record.get("record_id", "")))


def convert_classification_record(record: dict) -> None:
    # As in 03_matching/02: job_id from record_id|reference_type|reference_normalized,
    # document_group_id from record_id.
    rid = new_id(str(record.get("record_id", "")))
    record["record_id"] = rid
    key = "|".join(str(record.get(c, "")) for c in ("record_id", "reference_type", "reference_normalized"))
    record["job_id"] = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
    record["document_group_id"] = hashlib.sha1(rid.encode("utf-8")).hexdigest()[:16]


print(f"Documents in the last run: {len(manifest_ids):,} ({'old' if manifest_is_old else 'new'} id format); "
      f"ids occurring more than once: {sum(1 for n in base_counts.values() if n > 1) if manifest_is_old else len(base_counts):,}")
rewrite(TEXT_LOG, convert_text_record)
rewrite(CLASSIFICATION_LOG, convert_classification_record)
print("Done. Now re-run 02_court/04 (if not done yet), then 03_matching/01–03.")
