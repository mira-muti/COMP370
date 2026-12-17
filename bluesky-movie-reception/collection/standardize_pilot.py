"""Run from the project root with python3 data/standardize_pilot.py."""

import csv
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "data" / "standardized"
SOURCES = (
    ("The Drama", "data/raw/the_drama_pilot_merged.csv", 926, "the_drama.csv", "2026-03-20", "2026-04-17"),
    (
    "Michael",
    "data/raw/michael_recollection_20261123T182913_052152Z/michael_candidates_merged.csv",
    424,
    "michael.csv",
    "2026-04-10",
    "2026-05-08",
),
    (
        "Faces of Death",
        "data/raw/bluesky_faces_of_death_20261122_155924_845075.csv",
        235,
        "faces_of_death.csv",
        "2026-03-27",
        "2026-04-24",
    ),
)
SOURCE_COLUMNS = ("post_id", "movie", "platform", "text", "created_at", "author", "likes", "query")
OUTPUT_COLUMNS = ("post_id", "movie", "platform", "text", "created_at", "created_at_raw", "author", "likes", "query")


def standardize(movie, source, expected_count, start_date, end_date, seen_ids):
    start = datetime.fromisoformat(start_date).replace(tzinfo=timezone.utc)
    end = datetime.fromisoformat(end_date).replace(tzinfo=timezone.utc)
    with source.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        if (
            not reader.fieldnames
            or len(reader.fieldnames) != len(SOURCE_COLUMNS)
            or set(reader.fieldnames) != set(SOURCE_COLUMNS)
        ):
            raise ValueError(f"{source.name}: unexpected columns {reader.fieldnames}")
        try:
            rows = list(reader)
        except csv.Error as error:
            raise ValueError(f"{source.name}: malformed CSV near line {reader.line_num}: {error}") from error

    if len(rows) != expected_count:
        raise ValueError(f"{source.name}: expected {expected_count} rows, found {len(rows)}")

    missing = Counter()
    for row_number, row in enumerate(rows, start=2):
        location = f"{source.name}: record {row_number}"
        if None in row or None in row.values():
            raise ValueError(f"{location}: malformed CSV record")

        for column in ("post_id", "movie", "platform", "author"):
            if not row[column].strip():
                raise ValueError(f"{location}: missing required identifier {column}")
        if row["movie"].strip().casefold() != movie.casefold():
            raise ValueError(f"{location}: unexpected movie label")
        row["movie"] = movie

        post_id = row["post_id"]
        if post_id in seen_ids:
            raise ValueError(f"{location}: duplicate post_id {post_id}")
        seen_ids.add(post_id)

        original_timestamp = row["created_at"]
        if not original_timestamp.strip():
            raise ValueError(f"{location}: missing created_at timestamp")
        try:
            timestamp = datetime.fromisoformat(original_timestamp.replace("Z", "+00:00"))
            if timestamp.utcoffset() is None:
                raise ValueError("Missing timezone")
            timestamp = timestamp.astimezone(timezone.utc)
        except (ValueError, OverflowError) as error:
            raise ValueError(f"{location}: invalid created_at timestamp: {error}") from error
        if not start <= timestamp < end:
            raise ValueError(f"{location}: created_at outside observation window [{start_date}, {end_date}) UTC")

        row["created_at_raw"] = original_timestamp
        row["created_at"] = timestamp.isoformat(timespec="microseconds").replace("+00:00", "Z")
        missing.update(column for column in OUTPUT_COLUMNS if row[column] == "")

    print(f"{movie}: {len(rows)} validated rows, empty fields: {dict(missing) or 'none'}")
    return rows


def main():
    # Check every output path and validate every source before writing any output.
    datasets = []
    seen_ids = set()
    try:
        for _, _, _, filename, _, _ in SOURCES:
            output = OUTPUT_DIR / filename
            if output.exists() or output.is_symlink():
                raise FileExistsError(f"Output already exists: {output}. Move it aside before rerunning.")

        for movie, source, expected_count, filename, start_date, end_date in SOURCES:
            rows = standardize(movie, ROOT / source, expected_count, start_date, end_date, seen_ids)
            datasets.append((OUTPUT_DIR / filename, rows))

        OUTPUT_DIR.mkdir(exist_ok=True)
        for output, rows in datasets:
            with output.open("x", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=OUTPUT_COLUMNS)
                writer.writeheader()
                writer.writerows(rows)
            print(f"Wrote {output.relative_to(ROOT)}")
    except (OSError, ValueError, csv.Error) as error:
        raise SystemExit(str(error)) from error


if __name__ == "__main__":
    main()
