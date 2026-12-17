
# merge_drama.py
# COMP 370 — The Drama Pilot Dataset

import csv
from pathlib import Path
from datetime import datetime, timezone

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "raw"

# Only the five non-overlapping collection segments
FILES = [
    "bluesky_the_drama_20261121_174503_831659.csv",
    "bluesky_the_drama_20261121_174639_660440.csv",
    "bluesky_the_drama_20261121_175229_974742.csv",
    "bluesky_the_drama_20261121_175402_356309.csv",
    "bluesky_the_drama_20261121_175448_010321.csv",
]

OUTPUT_FILE = DATA_DIR / "the_drama_pilot_merged.csv"

START = datetime(2026, 3, 20, tzinfo=timezone.utc)
END = datetime(2026, 4, 17, tzinfo=timezone.utc)

all_rows = []
seen_ids = set()

duplicates = 0
empty_text = 0
outside_window = 0
invalid_timestamps = 0

expected_columns = [
    "post_id", "movie", "platform", "text",
    "created_at", "author", "likes", "query"
]

for filename in FILES:
    path = DATA_DIR / filename

    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")

    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)

        if reader.fieldnames != expected_columns:
            raise ValueError(
                f"Unexpected columns in {filename}: "
                f"{reader.fieldnames}"
            )

        rows = list(reader)

    print(f"{filename}: {len(rows)} rows")

    for row in rows:
        post_id = row["post_id"]

        if not post_id:
            raise ValueError(
                f"Missing post ID in {filename}"
            )

        if post_id in seen_ids:
            duplicates += 1
            continue

        seen_ids.add(post_id)

        try:
            created_at = datetime.fromisoformat(
                row["created_at"].replace("Z", "+00:00")
            )
            if created_at.tzinfo is None:
                raise ValueError("Missing timezone")
            created_at = created_at.astimezone(timezone.utc)
        except (ValueError, TypeError, AttributeError):
            invalid_timestamps += 1
            continue

        if not (START <= created_at < END):
            outside_window += 1
            continue

        if not row["text"].strip():
            empty_text += 1

        all_rows.append(row)

# Sort chronologically
all_rows.sort(key=lambda x: x["created_at"])

# Do not silently overwrite an existing merged dataset
with open(
    OUTPUT_FILE,
    "x",
    newline="",
    encoding="utf-8-sig"
) as f:
    writer = csv.DictWriter(
        f,
        fieldnames=expected_columns
    )
    writer.writeheader()
    writer.writerows(all_rows)

print("\n=== Merge Summary ===")
print("Input files:", len(FILES))
print("Unique date-valid posts:", len(all_rows))
print("Duplicate IDs:", duplicates)
print("Empty text:", empty_text)
print("Outside date window:", outside_window)
print("Invalid timestamps:", invalid_timestamps)
print("Saved to:", OUTPUT_FILE)
