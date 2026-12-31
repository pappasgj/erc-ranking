# ERC ranking

Universities and research centers ranked by European Research Council grants: the top 300 universities and the top 100 research centers in Europe and countries associated with the ERC, with national rankings, and countries by total grants and grants per million people. The method is described on the page itself.

GitHub Pages serves the site from the root of `main`.

## Update (every three months)

    python3 scripts/update.py     # Python 3 standard library only

1. This downloads the current CORDIS files and rewrites `data/` and `index.html`. It stops without changing anything if the download has clearly fewer grants than last time.
2. Read `data/review.md`. Name any new institution in `config/universities.json` or `config/centers.json` (or leave it out in `config/not_universities.json`), then run the script again.
3. Review the changes, commit and push.

## Corrections

They arrive as issues. Check the source, change `config/universities.json` or `config/awardees.csv`, run the update and close the issue.

A grant counts only for its official host in CORDIS.

## Files

| Path | What it is |
|---|---|
| `index.html` | The site. Generated, so do not edit it by hand |
| `scripts/template.html` | The page's text, style and methodology |
| `scripts/update.py`, `scripts/build.py` | Refresh the data; write the page |
| `config/awardees.csv` | Winners' names by CORDIS project number |
| `.github/ISSUE_TEMPLATE/correction.yml` | The correction form |
| `config/centers.json` | Research centers: name, country and kind (national or international organization) by CORDIS organisation number |
| `config/population.json` | Population by country (Eurostat; national statistics offices for the UK and Israel), for grants per million people |
| `config/universities.json` | Universities: names and countries by CORDIS organisation number |
| `config/not_universities.json` | Hosts left out of both rankings, such as hospitals and companies |
| `config/merged_records.json` | Records of the same institution that are added together |
| `fonts/` | Commissioner (SIL Open Font License), built into the page |
| `data/` | Results, as CSV and JSON |

Sources: CORDIS (European Commission) and the ERC winner lists.
