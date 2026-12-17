
# collect_bluesky.py
# COMP 370 Movie Release Project
# Reusable Bluesky Data Collection Pipeline
# PILOT VERSION — Not the final sampling protocol

import csv
import time
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path

from atproto import Client


# ==================================================
# 1. Collection Configuration
# ==================================================


MOVIE = "Faces of Death"
QUERY = '"Faces of Death" movie'

START_DATE = "2026-03-27"
END_DATE = "2026-04-24"  # Exclusive

LANGUAGE = "en"
SORT = "latest"

PAGE_SIZE = 100
MAX_PAGES = 5  # Pilot

# Keep pilot exports and the collection log at their existing project paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "raw"
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Unique filename for every run
RUN_ID = datetime.now(timezone.utc).strftime(
    "%Y%m%d_%H%M%S_%f"
)

MOVIE_SLUG = "".join(
    c if c.isalnum() else "_"
    for c in MOVIE.lower()
).strip("_")

OUTPUT_FILE = DATA_DIR / (
    f"bluesky_{MOVIE_SLUG}_{RUN_ID}.csv"
)

LOG_FILE = BASE_DIR / "collection_log.csv"


# ==================================================
# 2. Helpers
# ==================================================

def parse_timestamp(value):
    """Convert an ISO timestamp to UTC datetime."""
    dt = datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )

    if dt.tzinfo is None:
        raise ValueError(
            f"Timestamp has no timezone: {value}"
        )

    return dt.astimezone(timezone.utc)


def ensure_log_newline(path):
    """
    Ensure an existing CSV ends with a newline
    before appending another record.
    """
    if not path.exists() or path.stat().st_size == 0:
        return

    with open(path, "rb+") as f:
        f.seek(-1, 2)
        last_byte = f.read(1)

        if last_byte not in (b"\n", b"\r"):
            f.write(b"\n")


# ==================================================
# 3. Authentication
# ==================================================

print("=== Bluesky Collection Pilot ===")
print("Movie:", MOVIE)
print("Query:", QUERY)
print("Date range:", START_DATE, "to", END_DATE)
print("Maximum pages:", MAX_PAGES)

client = Client()

handle = input("\nEnter your Bluesky handle: ")
app_password = getpass("Enter your App Password: ")

client.login(handle, app_password)

# Do not retain the password unnecessarily
del app_password

print("\nSuccessfully connected to Bluesky!")


# ==================================================
# 4. Pagination + Deduplication
# ==================================================

all_posts = []
seen_uris = set()

cursor = None
pages_fetched = 0
collection_error = None

# True only when the API indicates there is no
# additional page to retrieve.
pagination_complete = False

for page in range(MAX_PAGES):

    params = {
        "q": QUERY,
        "since": f"{START_DATE}T00:00:00Z",
        "until": f"{END_DATE}T00:00:00Z",
        "lang": LANGUAGE,
        "sort": SORT,
        "limit": PAGE_SIZE,
    }

    if cursor:
        params["cursor"] = cursor

    try:
        response = client.app.bsky.feed.search_posts(
            params
        )
    except Exception as error:
        collection_error = (
            f"{type(error).__name__}: {error}"
        )
        print("\nAPI request failed:", collection_error)
        break

    pages_fetched += 1

    new_posts = 0

    for post in response.posts:
        if post.uri not in seen_uris:
            seen_uris.add(post.uri)
            all_posts.append(post)
            new_posts += 1

    print(
        f"Page {pages_fetched}: "
        f"{len(response.posts)} returned, "
        f"{new_posts} new posts"
    )

    cursor = response.cursor

    if not cursor or not response.posts:
        pagination_complete = True
        break

    # Small delay between requests
    if page < MAX_PAGES - 1:
        time.sleep(0.3)


raw_unique_posts = len(all_posts)

print("\n=== Retrieval Summary ===")
print("Pages fetched:", pages_fetched)
print("Raw unique posts:", raw_unique_posts)
print("Pagination complete:", pagination_complete)


# ==================================================
# 5. Date Validation
# ==================================================

start_dt = datetime.fromisoformat(
    START_DATE
).replace(tzinfo=timezone.utc)

end_dt = datetime.fromisoformat(
    END_DATE
).replace(tzinfo=timezone.utc)

if start_dt >= end_dt:
    raise ValueError(
        "START_DATE must be earlier than END_DATE"
    )

valid_posts = []
outside_posts = []
invalid_timestamp_posts = []

for post in all_posts:

    try:
        created_at = parse_timestamp(
            post.record.created_at
        )
    except (ValueError, TypeError, AttributeError):
        invalid_timestamp_posts.append(post)
        continue

    if start_dt <= created_at < end_dt:
        valid_posts.append(post)
    else:
        outside_posts.append(post)

print("\n=== Date Validation ===")
print("Raw unique posts:", raw_unique_posts)
print("Within date window:", len(valid_posts))
print("Outside date window:", len(outside_posts))
print("Invalid timestamps:", len(invalid_timestamp_posts))

# Only date-valid posts enter the exported CSV.
# Relevance and English eligibility are NOT
# automatically confirmed.
export_posts = valid_posts


# ==================================================
# 6. CSV Export
# ==================================================

with open(
    OUTPUT_FILE,
    "x",
    newline="",
    encoding="utf-8"
) as file:

    writer = csv.writer(file)

    writer.writerow([
        "post_id",
        "movie",
        "platform",
        "text",
        "created_at",
        "author",
        "likes",
        "query"
    ])

    for post in export_posts:
        writer.writerow([
            post.uri,
            MOVIE,
            "Bluesky",
            post.record.text,
            post.record.created_at,
            post.author.handle,
            post.like_count or 0,
            QUERY
        ])

print(
    f"\nSaved {len(export_posts)} posts to "
    f"{OUTPUT_FILE}"
)


# ==================================================
# 7. Automated Collection Log
# ==================================================

log_fields = [
    "platform",
    "movie",
    "query",
    "start_date",
    "end_date",
    "pages_fetched",
    "unique_posts",
    "pagination_complete",
    "eligible_posts",
    "notes"
]

# Ensure the existing manually created CSV is
# properly separated from new records.
ensure_log_newline(LOG_FILE)

log_needs_header = (
    not LOG_FILE.exists()
    or LOG_FILE.stat().st_size == 0
)

if collection_error:
    retrieval_status = "API_ERROR"
elif pagination_complete:
    retrieval_status = "PAGINATION_ENDED"
else:
    retrieval_status = "PAGE_LIMIT_REACHED"

with open(
    LOG_FILE,
    "a",
    newline="",
    encoding="utf-8"
) as file:

    writer = csv.DictWriter(
        file,
        fieldnames=log_fields
    )

    if log_needs_header:
        writer.writeheader()

    writer.writerow({
        "platform": "Bluesky",
        "movie": MOVIE,
        "query": QUERY,
        "start_date": START_DATE,
        "end_date": END_DATE,
        "pages_fetched": pages_fetched,
        "unique_posts": len(export_posts),
        "pagination_complete": (
            "Yes" if pagination_complete else "No"
        ),
        "eligible_posts": "",
        "notes": (
            f"Automated pilot; "
            f"collected_at="
            f"{datetime.now(timezone.utc).isoformat()}; "
            f"raw_unique_posts={raw_unique_posts}; "
            f"date_valid_posts={len(valid_posts)}; "
            f"outside_window={len(outside_posts)}; "
            f"invalid_timestamps="
            f"{len(invalid_timestamp_posts)}; "
            f"retrieval_status={retrieval_status}; "
            f"output_file={OUTPUT_FILE.name}; "
            f"max_pages={MAX_PAGES}; "
            f"page_size={PAGE_SIZE}; "
            f"sort={SORT}; "
            f"language={LANGUAGE}; "
            f"error={collection_error or 'none'}; "
            f"eligibility not screened"
        )
    })

print(f"Collection log updated: {LOG_FILE}")


# ==================================================
# 8. Final Summary
# ==================================================

print("\n=== Final Summary ===")
print("Movie:", MOVIE)
print("Raw unique posts:", raw_unique_posts)
print("Date-valid posts:", len(export_posts))
print("Pages fetched:", pages_fetched)
print("Retrieval status:", retrieval_status)
print("Pagination complete:", pagination_complete)
print("CSV:", OUTPUT_FILE.name)
print("Collection log:", LOG_FILE.name)

print("\nPilot collection finished.")
