VoteHub public polling API
==========================

URL: https://polling.votehub.com/polls
Queries saved:
- us-senator.json        https://polling.votehub.com/polls?poll_type=us-senator&limit=500&offset=0
- governor.json          https://polling.votehub.com/polls?poll_type=governor&limit=500&offset=0
- us-representative.json https://polling.votehub.com/polls?poll_type=us-representative&limit=500&offset=0
Fetched: 2026-12-18 13:14 UTC
User-Agent used for the fetch: election-watch-discord/0.1 (polling bot)

Each response is a JSON object {"items": [...], "total": N}. The endpoint is
paginated: limit is at most 500 (above that it answers HTTP 422) and offset
walks the pages. The adapter requests the three race poll types separately,
follows the offset pages, and caches the merged records. No auth, no key.

The older endpoint https://api.votehub.com/polls returned the whole database as
one JSON array; on 2026-12-18 it answered HTTP 500 with a database connection
error (the database host no longer resolves). VoteHub's own polls page now
reads from polling.votehub.com.

Records are unmodified. "items" is trimmed to the records listed below and
"total" is set to the number kept so the trimmed page is self-consistent.

us-senator.json
- 2026 Idaho            US Senate, VoteNexus, partisan DEM, sponsor "Knock Every Door"
- 2026 Ohio             US Senate, VoteHub/Verasight, LV, 4 answers, sponsor "VoteHub"
- 2026 Texas            US Senate, Cor Strategies, partisan REP, no sponsor
- 2026 Michigan         US Senate, Z to A Research, partisan DEM, sponsor "Rust Belt Rising"
- 2026 North Carolina   US Senate, Public Policy Polling, RV
- 2026 Texas Democratic primary poll (not a general-election race -> must be ignored)

governor.json
- 2026 Iowa             Governor, YouGov, LV, sample 2245

us-representative.json
- 2026 CA-01            US House, California district 01, sponsor listed

Record order is the API's own (newest first); the adapter re-sorts by end date.
