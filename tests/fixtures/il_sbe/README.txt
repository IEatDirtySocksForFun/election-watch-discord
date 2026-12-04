Illinois State Board of Elections — ElectionVoteTotals.aspx
=========================================================

Recorded: 2026-10-27. The page was showing the 2026 GENERAL PRIMARY (the newest
election at the time); the 2026 general election page is not published yet.

  federal_statewide.html  https://www.elections.il.gov/electionoperations/ElectionVoteTotals.aspx
                          (default "Federal / Statewide" category; 7 office blocks kept:
                           US SENATOR, GOVERNOR AND LIEUTENANT GOVERNOR, ATTORNEY GENERAL,
                           SECRETARY OF STATE, COMPTROLLER, TREASURER, 1ST CONGRESS)
  state_senate.html       .../ElectionVoteTotals.aspx?ID=<token>&OfficeType=<token>  ("Senate")
                          (first 2 blocks: 2ND SENATE, 3RD SENATE)
  state_house.html        .../ElectionVoteTotals.aspx?ID=<token>&OfficeType=<token>  ("District All")
                          (first 2 blocks: 1ST REPRESENTATIVE, 2ND REPRESENTATIVE)

Trimmed for the fixture: the page is cut from just before the election dropdown to
the end of the last kept office block, so the ASP.NET scaffolding, the dropdown and
the category menu are intact while the other office tables are dropped. Vote totals
are the real primary-night numbers from the SBE page.

Recorded: 2026-12-04. The page was showing the 2026 GENERAL ELECTION (the newest
election, dropdown value 71); the general-election page is now published.

  general_statewide.html  https://www.elections.il.gov/electionoperations/ElectionVoteTotals.aspx
                          (default "Federal / Statewide" category; 3 office blocks kept:
                           US SENATOR, GOVERNOR AND LIEUTENANT GOVERNOR, 1ST CONGRESS)

Trimmed for the fixture: the page is cut at the "Election Results" title and runs
through the election dropdown and the category menu, then the three kept office
blocks; the office tables between GOVERNOR and 1ST CONGRESS are dropped. Vote totals
are the live general-election numbers fetched 2026-12-04. Compared with the October
primary fixture, each office header here carries an element id before its class
attribute and the office has no "Download Results" link yet.
