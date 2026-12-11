Kansas Secretary of State — 2026 general election, certified precinct workbooks
Fetched 2026-12-11 from https://sos.ks.gov/elections/election-results.html

Files (one per office, page HTTP 200, Excel 2007+):

  https://sos.ks.gov/elections/26elec/2026-General-Election-United-States-Senate-Precinct-Level-Results.xlsx
  https://sos.ks.gov/elections/26elec/2026-General-Election-United-States-House-of-Representatives-Precinct-Level-Results.xlsx
  https://sos.ks.gov/elections/26elec/2026-General-Election-Governor-Precinct-Level-Results.xlsx
  https://sos.ks.gov/elections/26elec/2026-General-Election-Secretary-of-State-Precinct-Level-Results.xlsx
  https://sos.ks.gov/elections/26elec/2026-General-Election-Attorney-General-Precinct-Level-Results.xlsx
  https://sos.ks.gov/elections/26elec/2026-General-Election-State-Treasurer-Precinct-Level-Results.xlsx
  https://sos.ks.gov/elections/26elec/2026-General-Election-Commissioner-of-Insurance-Precinct-Level-Results.xlsx

The certified totals PDF the workbooks are checked against:

  https://sos.ks.gov/elections/26elec/2026-General-Election-Official-Vote-Totals.pdf

What was trimmed (no value was edited):

- Every workbook keeps all sheets, styles and shared strings; only rows were dropped from sheet 1
  and from the four county sheets.
- Sheet 1 keeps the header and the first precinct row of every (race, candidate) pair. It is the
  flat County/Precinct/Race/Candidate/Party/Votes table; the surviving rows only define the races
  and candidates, so sheet-1 votes in a fixture are a handful, not a statewide count.
- The four county sheets (Johnson, Sedgwick, Shawnee, Wyandotte) keep the header and label rows,
  two precinct rows, one Johnson row whose cells read REDACTED, and the untouched COUNTY TOTALS
  row. County totals are therefore complete and real.
- Consequences: the statewide total in a fixture is "county totals rows + the sheet-1 rows that
  survived trimming", and precinct counts are small (one sheet-1 precinct plus the kept county
  rows). `tests/test_results_ks_official.py` states each expected number, with the county-total
  breakdown in a comment.

- The docProps `creator` and `lastModifiedBy` fields are replaced with "Kansas Secretary of
  State"; the `created` and `modified` timestamps are unchanged.

Layout notes for future trims:

- Sheet 1 has 101 counties and 3,021 precincts in the published file; Johnson, Sedgwick, Shawnee
  and Wyandotte are NOT in sheet 1 and sit on sheets 2-5 (591, 558, 247 and 148 precinct rows).
- County sheets do not follow sheet 1's candidate order, and Sedgwick/Wyandotte offset the
  candidate label row; the parser matches totals by surname in label order.
- Wyandotte's House sheet carries the 2nd and 3rd district columns side by side.
- The workbooks differ from the PDF by one vote for six candidates (Holscher 562,368,
  Coover 112,473, Day 526,061, Luengo 489,754, Mann 563,795, Sykes 523,536 in the workbooks; each
  one lower in the PDF). The PDF is treated as authoritative.
