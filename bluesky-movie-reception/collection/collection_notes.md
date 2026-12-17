# Bluesky Data Collection and Processing Notes

**COMP 370 — Final Project: Movie Release**

**Platform:** Bluesky
**Movies:** The Drama, Michael, Faces of Death
**Last updated:** November 23, 2026

## 1. Collection Overview

We collected Bluesky posts about three movies: *The Drama* (focal movie), *Michael*, and *Faces of Death* (comparison movies).

All observation windows use UTC timestamps, with the starting timestamp inclusive and the ending timestamp exclusive.

The counts below represent unique, date-valid **raw candidate posts**, not the final eligible dataset. English-language eligibility and movie relevance have not yet been fully verified.

| Movie           | Exact Search Query             | Observation Window (UTC) | Candidate Posts | Pagination Status                       |
| --------------- | ------------------------------ | ------------------------ | --------------: | --------------------------------------- |
| The Drama       | `"The Drama" Zendaya`        | 2026-03-20 to 2026-04-17 |             926 | Ended in all five segments              |
| Michael         | `"Michael" "Jaafar Jackson"` | 2026-04-10 to 2026-05-08 |             424 | Ended in all four recollection segments |
| Faces of Death  | `"Faces of Death" movie`     | 2026-03-27 to 2026-04-24 |             235 | Ended after three pages                 |
| **Total** |                                |                          | **1,585** |                                         |

The collection exceeds the COMP 370 minimum of 500 posts at the raw candidate stage. The final eligible count will be determined after English-language and movie-relevance screening.

## 2. Collection Method

### 2.1 Platform and API

The collector uses Bluesky post search with `lang=en`, `sort=latest`, and up to 100 posts per page. It follows the returned cursor, deduplicates by post URI, and checks timestamps against the requested UTC window. A search returning no further cursor records pagination ending for that request. Coverage of all relevant Bluesky posts remains unknown.

### 2.2 Local source files

The standardizer reads `data/raw/the_drama_pilot_merged.csv`, `data/raw/michael_recollection_20261123T182913_052152Z/michael_candidates_merged.csv`, and `data/raw/bluesky_faces_of_death_20261122_155924_845075.csv`.

The four Michael recollection segments returned 51, 140, 173, and 60 posts in chronological segment order, with no next cursor in each run. The merge retained all 410 baseline posts from `data/raw/michael_collection.csv` and added 14 distinct IDs. The segment exports and `segment_log.csv` are kept with the merged CSV. Earlier records remain in the root `collection_log.csv`.
