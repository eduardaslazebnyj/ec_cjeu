# eccjeu

## Source data

### European Commission antitrust case registry

`input/case-data-AT.json` is the Commission's export of its antitrust and cartel cases:

- **Dataset:** EU Competition: Antitrust and Cartel case publications (European Commission, DG Competition)
- **Downloaded from:** https://data.europa.eu/data/datasets/18489cb7-bce7-4d44-a138-795b390d2109~~1?locale=en
- **Snapshot date:** 30 June 2026 (downloaded 30.06.2026)
- **SHA-256:** `7c099eeac9d689da9f0b4ec9aa5bd0efa41ddfbc9891bc85d3876431a205a9be`
- **Contents:** 751 cases
- **Read by:** `code/01_commission/01_download_com_registry.ipynb`, which records this date and the file's SHA-256 in its outputs (summary sheet of `output/com_registry/com_registry.xlsx`)

The page always serves the current export, so a new download will differ from this
file. Use the SHA-256 to confirm that a copy is the snapshot used here.

A later export (downloaded 17 December 2026, 762 cases, SHA-256
`d752f65434260b99c41ce5c31ed4e605fd8cee0211c728844c64b958b96696da`) was not used:
it leaves `caseInitiationDate` and `caseType` empty for every case.
