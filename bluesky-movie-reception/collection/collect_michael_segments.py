"""Collect and merge Michael candidates. Use --authenticated to log in privately."""

import argparse
import csv
import json
import re
import subprocess
import time
from datetime import datetime, timedelta, timezone
from getpass import getpass
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
BASELINE = RAW_DIR / "michael_collection.csv"
START = datetime(2026, 4, 10, tzinfo=timezone.utc)
END = datetime(2026, 5, 8, tzinfo=timezone.utc)
MOVIE = "Michael"
QUERY = '"Michael" "Jaafar Jackson"'
LANGUAGE = "en"
SORT = "latest"
LIMIT = 100
MAX_PAGES = 5
ENDPOINT = "https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts"
COLUMNS = ("post_id", "movie", "platform", "text", "created_at", "author", "likes", "query")
LOG_COLUMNS = (
    "since_utc", "until_utc", "pages", "rows", "unique_ids", "outside_segment",
    "outside_overall_window", "status", "detail", "file",
)
POST_URI = re.compile(r"at://[^/\s]+/app\.bsky\.feed\.post/[^/\s]+")


class CollectionError(Exception):
    pass


def utc(value):
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def validate(row):
    if set(row) != set(COLUMNS) or any(not isinstance(row[key], str) for key in COLUMNS):
        raise ValueError("Unexpected post schema")
    if not POST_URI.fullmatch(row["post_id"]):
        raise ValueError("Missing or invalid Bluesky post URI")
    if (row["movie"], row["platform"], row["query"]) != (MOVIE, "Bluesky", QUERY):
        raise ValueError("Unexpected movie, platform, or query")
    if not row["author"].strip() or not re.fullmatch(r"[0-9]+", row["likes"]):
        raise ValueError("Invalid author or likes")
    stamp = datetime.fromisoformat(row["created_at"].replace("Z", "+00:00"))
    if stamp.utcoffset() is None:
        raise ValueError("Timestamp missing timezone")
    return stamp.astimezone(timezone.utc)


def read_baseline():
    with BASELINE.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError("Unexpected Michael baseline columns")
        records = list(reader)
    rows = {row["post_id"]: row for row in records}
    if len(rows) != 410 or len(records) != 410:
        raise ValueError("Expected 410 distinct Michael baseline IDs")
    if any(not START <= validate(row) < END for row in records):
        raise ValueError("Baseline timestamp outside the overall window")
    return rows


def public_search(params):
    # Use the system curl trust store and leave certificate verification enabled.
    try:
        result = subprocess.run(
            ["curl", "--silent", "--show-error", "--max-time", "30", "--write-out",
             "\n%{http_code}", f"{ENDPOINT}?{urlencode(params)}"],
            capture_output=True, check=True,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        detail = error.stderr.decode(errors="replace").strip() if getattr(error, "stderr", None) else str(error)
        raise CollectionError(f"Network error: {detail}") from None
    body, status = result.stdout.rsplit(b"\n", 1)
    if status != b"200":
        problems = {b"401": "authentication required", b"403": "request forbidden", b"429": "rate limited"}
        raise CollectionError(f"HTTP {status.decode()}: {problems.get(status, 'API error')}")
    try:
        return json.loads(body)
    except (UnicodeError, ValueError):
        raise CollectionError("API response was not valid JSON") from None


def authenticated_search():
    from atproto import Client

    client = Client()
    try:
        client.login(input("Bluesky handle: ").strip(), getpass("Bluesky app password: "))
    except Exception as error:
        raise CollectionError(f"Bluesky login failed ({type(error).__name__}).") from None

    def search(params):
        try:
            result = client.app.bsky.feed.search_posts(params)
            return result.model_dump(by_alias=True)
        except Exception as error:
            response = getattr(error, "response", None)
            status = getattr(response, "status_code", None)
            raise CollectionError(f"Authenticated API error ({status or type(error).__name__}).") from None

    return search


def write_csv(path, columns, rows):
    with path.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def collect_segment(search, start, end):
    rows, stamps, used_cursors = [], [], set()
    cursor = None
    pages = 0
    for _ in range(MAX_PAGES):
        params = dict(q=QUERY, lang=LANGUAGE, sort=SORT, limit=LIMIT, since=utc(start), until=utc(end))
        if cursor is not None:
            params["cursor"] = cursor
        try:
            response = search(params)
        except CollectionError as error:
            return rows, stamps, pages, "API_ERROR", str(error)
        pages += 1
        try:
            posts = response["posts"]
            next_cursor = response.get("cursor")
            if not isinstance(posts, list) or len(posts) > LIMIT:
                raise ValueError("Invalid response posts list")
            if next_cursor is not None and not isinstance(next_cursor, str):
                raise ValueError("Invalid cursor type")
            for post in posts:
                record = post["record"]
                likes = post.get("likeCount", 0)
                row = dict(
                    post_id=post["uri"], movie=MOVIE, platform="Bluesky",
                    text=record["text"], created_at=record["createdAt"],
                    author=post["author"]["handle"], likes=str(likes if likes is not None else 0),
                    query=QUERY,
                )
                stamp = validate(row)
                rows.append(row)
                stamps.append(stamp)
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError) as error:
            return rows, stamps, pages, "INVALID_RESPONSE", str(error)
        if next_cursor is None:
            return rows, stamps, pages, "CURSOR_ENDED", ""
        if not posts:
            return rows, stamps, pages, "EMPTY_PAGE_WITH_CURSOR", ""
        if not next_cursor or next_cursor in used_cursors:
            return rows, stamps, pages, "INVALID_OR_REPEATED_CURSOR", ""
        used_cursors.add(next_cursor)
        cursor = next_cursor
        if pages < MAX_PAGES:
            time.sleep(0.3)
    return rows, stamps, pages, "PAGE_CAP", ""


def run(search, folder, baseline):
    folder.mkdir()
    log = folder / "segment_log.csv"
    queue = [(START + timedelta(days=i), START + timedelta(days=i + 7)) for i in range(0, 28, 7)]
    merged = dict(baseline)
    origins = {post_id: BASELINE.name for post_id in baseline}
    retrieved, differences = set(), []
    try:
        with log.open("x", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(LOG_COLUMNS)
            while queue:
                start, end = queue.pop(0)
                rows, stamps, pages, status, detail = collect_segment(search, start, end)
                label = f"michael_{start:%Y%m%dT%H%M%SZ}_{end:%Y%m%dT%H%M%SZ}.csv"
                if pages or rows:
                    write_csv(folder / label, COLUMNS, rows)
                else:
                    label = ""
                unique = {row["post_id"] for row in rows}
                outside_segment = sum(not start <= stamp < end for stamp in stamps)
                outside_overall = sum(not START <= stamp < END for stamp in stamps)
                writer.writerow((utc(start), utc(end), pages, len(rows), len(unique),
                                 outside_segment, outside_overall, status, detail, label))
                file.flush()
                print(f"{utc(start)} to {utc(end)}: {len(rows)} rows, {len(unique)} unique, "
                      f"{pages} pages, {status} {detail}", flush=True)
                if status not in ("PAGE_CAP", "CURSOR_ENDED"):
                    raise CollectionError(f"Unresolved segment: {status} {detail}".strip())
                for row, stamp in zip(rows, stamps):
                    if not START <= stamp < END:
                        continue
                    post_id = row["post_id"]
                    retrieved.add(post_id)
                    if post_id in merged:
                        changed = [key for key in COLUMNS if merged[post_id][key] != row[key]]
                        if changed:
                            differences.append(dict(post_id=post_id, retained_file=origins[post_id],
                                                    other_file=label, fields="|".join(changed)))
                    else:
                        merged[post_id] = row
                        origins[post_id] = label
                if status == "PAGE_CAP":
                    seconds = int((end - start).total_seconds())
                    if seconds <= 1:
                        raise CollectionError("Page cap reached in a one-second segment")
                    midpoint = start + timedelta(seconds=seconds // 2)
                    queue[0:0] = [(start, midpoint), (midpoint, end)]
                if queue:
                    time.sleep(0.3)
    finally:
        write_csv(folder / "field_differences.csv",
                  ("post_id", "retained_file", "other_file", "fields"), differences)

    overlap = retrieved & baseline.keys()
    new_ids = retrieved - baseline.keys()
    if merged.keys() != baseline.keys() | new_ids or any(merged[k] != row for k, row in baseline.items()):
        raise ValueError("Merge failed to preserve the baseline and the distinct new IDs")
    output = folder / "michael_candidates_merged.csv"
    write_csv(output, COLUMNS, merged.values())
    with output.open(encoding="utf-8", newline="") as file:
        saved = list(csv.DictReader(file, strict=True))
    if saved != list(merged.values()) or len(saved) != 410 + len(new_ids):
        raise ValueError("Saved merge failed verification")
    print(f"Overlapping baseline IDs: {len(overlap)}; new IDs: {len(new_ids)}; merged: {len(saved)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authenticated", action="store_true", help="Prompt for a Bluesky app password.")
    args = parser.parse_args()
    try:
        baseline = read_baseline()
        search = authenticated_search() if args.authenticated else public_search
        folder = RAW_DIR / f"michael_recollection_{datetime.now(timezone.utc):%Y%m%dT%H%M%S_%fZ}"
        print(f"Run folder: {folder}", flush=True)
        run(search, folder, baseline)
    except (CollectionError, OSError, ValueError, csv.Error) as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
