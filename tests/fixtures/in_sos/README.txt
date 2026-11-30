Indiana ENR JSON (enr.indianavoters.in.gov)
==========================================

2024 general (archive folder)

Recorded: 2026-10-27, from the 2024 general election folder.

  settings.json                    https://enr.indianavoters.in.gov/archive/2024General/data/settings.json
  statewideElectionsC_A.json       https://enr.indianavoters.in.gov/archive/2024General/data/statewideElectionsC_A.json
  OffCatC_1006_A.json              .../data/OffCatC_1006_A.json   (US Senator)
  OffCatC_1005_A.json              .../data/OffCatC_1005_A.json   (US Representative)
  OffCatC_1007_A.json              .../data/OffCatC_1007_A.json   (Governor & Lt. Governor)
  OffCatC_1018_A.json              .../data/OffCatC_1018_A.json   (State Senator)
  OffCatC_1039_A.json              .../data/OffCatC_1039_A.json   (State Representative)

Trimmed for the fixture:
  - settings.json keeps the Root metadata only (the 26-party PolParties table is dropped).
  - statewideElectionsC_A.json keeps five office categories, without the long
    OFFICE_CATEGORY_DESCRIPTION blurbs.
  - the OffCatC files keep StatewideSummary.Race (one race for single-race categories,
    the first two districts for the district categories, at most 5 candidates each)
    and drop OfficeCategory.Regions (every county, hundreds of KB) plus the
    now-unused keys VOTE_FOR / ALLREPORTED etc. Vote counts and isWinner flags are
    the real 2024 certified numbers.

2026 general (current election, site folder)

Recorded: 2026-11-30, from the folder the results app reads. The
archive/2026General folder answered 404 on the same day, so only this copy existed.

  settings.json                    https://enr.indianavoters.in.gov/site/data/settings.json
  statewideElectionsC_B.json       https://enr.indianavoters.in.gov/site/data/statewideElectionsC_B.json
  OffCatC_1037_B.json              .../data/OffCatC_1037_B.json   (Treasurer of State)
  OffCatC_1041_B.json              .../data/OffCatC_1041_B.json   (Secretary of State)
  OffCatC_1047_B.json              .../data/OffCatC_1047_B.json   (State Comptroller (Auditor of State))
  OffCatC_1005_B.json              .../data/OffCatC_1005_B.json   (US Representative, first two districts)
  OffCatC_1018_B.json              .../data/OffCatC_1018_B.json   (State Senator, first two districts)
  OffCatC_1040_B.json              .../data/OffCatC_1040_B.json   (State Representative, first two districts)

Trimmed for the fixture:
  - settings.json keeps the Root metadata only (the party table is dropped). VersionType
    is B, and CurrentElection names 11/03/2026.
  - statewideElectionsC_B.json keeps every heading and office category, without the
    OFFICE_CATEGORY_DESCRIPTION blurbs. State Representative is category 1040; 1039
    is "Other" for this election.
  - the OffCatC files keep Root.WriteTime and StatewideSummary.Race (the first two
    districts for the district categories, at most 5 candidates each) and drop
    OfficeCategory.Regions. Vote counts and isWinner flags are the real 2026 general
    numbers as published on the fetch date.
