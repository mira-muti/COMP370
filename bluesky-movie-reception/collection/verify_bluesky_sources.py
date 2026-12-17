"""Compare the 1,585 current raw candidates with public Bluesky post views.

Run from the project root with python3 collection/verify_bluesky_sources.py
when ready to make live requests. The script prints results without editing files.
"""

import csv
import re
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from atproto import Client

RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"
SOURCES = (
    ("The Drama", "the_drama_pilot_merged.csv", 926),
    ("Michael", "michael_recollection_20261123T182913_052152Z/michael_candidates_merged.csv", 424),
    ("Faces of Death", "bluesky_faces_of_death_20261122_155924_845075.csv", 235),
)
COLUMNS = ("post_id", "movie", "platform", "text", "created_at", "author", "likes", "query")
POST_URI = re.compile(r"at://(did:[^/\s]+)/app\.bsky\.feed\.post/[^/\s]+")
BATCH_SIZE = 25
PUBLIC_APPVIEW = "https://public.api.bsky.app"


def as_utc(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.utcoffset() is None:
        raise ValueError("Timestamp lacks a UTC offset")
    return stamp.astimezone(timezone.utc)


def read_sources():
    records = {}
    for movie, filename, expected_count in SOURCES:
        path = RAW_DIR / filename
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file, strict=True)
            if tuple(reader.fieldnames or ()) != COLUMNS:
                raise ValueError(f"{path}: unexpected CSV columns")
            rows = list(reader)
        if len(rows) != expected_count:
            raise ValueError(f"{path}: expected {expected_count} rows, found {len(rows)}")
        for number, row in enumerate(rows, start=2):
            if (
                None in row or None in row.values()
                or row["movie"] != movie or row["platform"] != "Bluesky"
                or not POST_URI.fullmatch(row["post_id"])
                or row["post_id"] in records
            ):
                raise ValueError(f"{path}: invalid source record {number}")
            try:
                as_utc(row["created_at"])
            except (ValueError, OverflowError) as error:
                raise ValueError(f"{path}: invalid timestamp in record {number}") from error
            records[row["post_id"]] = row
    return records


def compare_post(row, post):
    record = post.record
    if not isinstance(record, dict):
        record = record.model_dump(by_alias=True)
    if not isinstance(record.get("text"), str) or not isinstance(record.get("createdAt"), str):
        raise ValueError("Live response lacks comparable text or timestamp")

    differences = []
    if post.author.did != POST_URI.fullmatch(row["post_id"])[1]:
        differences.append("author DID")
    if record["text"] != row["text"]:
        differences.append("text")
    if as_utc(record["createdAt"]) != as_utc(row["created_at"]):
        differences.append("created_at")

    # Handles and counts may change after collection. Collectors also use 0 for missing likes.
    observations = []
    if post.author.handle != row["author"]:
        observations.append("author handle changed")
    if post.like_count is None:
        observations.append("live like count unavailable")
    elif str(post.like_count) != row["likes"]:
        observations.append("like count differs")
    return differences, observations


def main():
    try:
        records = read_sources()
    except (OSError, ValueError, csv.Error) as error:
        raise SystemExit(f"Local validation failed: {error}") from None

    client = Client(base_url=PUBLIC_APPVIEW)
    ids = list(records)
    counts = {movie: Counter() for movie, _, _ in SOURCES}
    error = None
    for offset in range(0, len(ids), BATCH_SIZE):
        batch = ids[offset:offset + BATCH_SIZE]
        if offset:
            time.sleep(0.3)
        try:
            response = client.app.bsky.feed.get_posts({"uris": batch})
        except Exception as exc:
            # Stop without retrying on API, authentication, and rate-limit failures.
            error = f"Batch starting at post {offset + 1} failed: {exc}"
            break
        by_uri = {post.uri: post for post in response.posts}
        if len(by_uri) != len(response.posts) or by_uri.keys() - set(batch):
            error = f"Batch starting at post {offset + 1} returned duplicate or unrequested URIs."
            break

        for uri in batch:
            row = records[uri]
            tally = counts[row["movie"]]
            post = by_uri.get(uri)
            if post is None:
                tally["not_returned"] += 1
                print(f"{row['movie']} | {uri} | not returned")
                continue
            try:
                differences, observations = compare_post(row, post)
            except (ValueError, OverflowError) as exc:
                tally["unverifiable"] += 1
                print(f"{row['movie']} | {uri} | unverifiable: {exc}")
                continue
            tally["mismatch" if differences else "matched"] += 1
            if differences or observations:
                details = [*(f"mismatch: {field}" for field in differences), *observations]
                print(f"{row['movie']} | {uri} | {'; '.join(details)}")

    print("\nLive verification totals")
    for movie, _, expected in SOURCES:
        tally = counts[movie]
        unchecked = expected - sum(tally.values())
        print(
            f"{movie}: {tally['matched']} matched, {tally['mismatch']} mismatched, "
            f"{tally['not_returned']} not returned, {tally['unverifiable']} unverifiable, "
            f"{unchecked} unchecked"
        )
    print("A post not returned is unverified. Live lookup does not establish historical search coverage.")
    if error:
        raise SystemExit(error)
    if any(tally["mismatch"] or tally["not_returned"] or tally["unverifiable"] for tally in counts.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
