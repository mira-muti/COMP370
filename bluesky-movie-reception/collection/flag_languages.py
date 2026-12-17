"""Run with Python 3.12: python3 data/flag_languages.py"""

import csv
import re
from collections import Counter
from pathlib import Path

from lingua import Language, LanguageDetectorBuilder

DATA_DIR = Path(__file__).resolve().parent
INPUT_DIR = DATA_DIR / "standardized"
OUTPUT_DIR = DATA_DIR / "language_v1"
FILES = {"the_drama.csv": 926, "michael.csv": 424, "faces_of_death.csv": 235}
INPUT_COLUMNS = (
    "post_id", "movie", "platform", "text", "created_at", "created_at_raw",
    "author", "likes", "query",
)
LANGUAGE_COLUMNS = ("language_status", "language_code", "language_review_reason")
URL_OR_MENTION = re.compile(r"https?://\S+|(?<!\w)@[\w.-]+", re.IGNORECASE)
# Count common emoji code points as an approximation, not as rendered glyphs.
EMOJI = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u20E3]")
MIN_LETTERS = 12
MIN_SCORE = 0.65
MIN_MARGIN = 0.20


def classify(text, detector):
    if not text.strip():
        return "blank", "", "no_text"

    detection_text = URL_OR_MENTION.sub(" ", text)
    letters = sum(char.isalpha() for char in detection_text)
    emoji_count = len(EMOJI.findall(detection_text))
    reasons = []
    if letters < MIN_LETTERS:
        reasons.append("very_short")
    if emoji_count >= 2 and emoji_count * 2 >= letters:
        reasons.append("emoji_heavy")
    if reasons:
        return "uncertain", "", "|".join(reasons)

    scores = detector.compute_language_confidence_values(detection_text)
    best, second = scores[:2]
    if best.value < MIN_SCORE or best.value - second.value < MIN_MARGIN:
        reasons.append("ambiguous_prediction")

    # Require a substantial span in each language before flagging a mixed post.
    span_languages = {
        span.language
        for span in detector.detect_multiple_languages_of(detection_text)
        if sum(char.isalpha() for char in detection_text[span.start_index:span.end_index])
        >= MIN_LETTERS
    }
    if len(span_languages) > 1:
        reasons.append("possible_mixed_language")

    code = best.language.iso_code_639_1.name.lower() if best.value > 0 else ""
    if reasons:
        return "uncertain", code, "|".join(reasons)
    status = "likely_english" if best.language == Language.ENGLISH else "likely_non_english"
    return status, code, ""


def main():
    try:
        for name in FILES:
            output = OUTPUT_DIR / name
            if output.exists() or output.is_symlink():
                raise FileExistsError(f"Output already exists: {output}. Move it aside before rerunning.")

        detector = LanguageDetectorBuilder.from_all_languages().build()
        datasets = {}
        for name, expected_count in FILES.items():
            with (INPUT_DIR / name).open(encoding="utf-8", newline="") as file:
                reader = csv.DictReader(file, strict=True)
                if tuple(reader.fieldnames or ()) != INPUT_COLUMNS:
                    raise ValueError(f"{name}: unexpected standardized columns")
                rows = list(reader)
            if len(rows) != expected_count:
                raise ValueError(f"{name}: expected {expected_count} rows, found {len(rows)}")
            for number, row in enumerate(rows, start=2):
                if None in row or None in row.values():
                    raise ValueError(f"{name}: malformed CSV record {number}")
                row.update(zip(LANGUAGE_COLUMNS, classify(row["text"], detector)))
            datasets[name] = rows

        OUTPUT_DIR.mkdir(exist_ok=True)
        for name, rows in datasets.items():
            with (OUTPUT_DIR / name).open("x", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=INPUT_COLUMNS + LANGUAGE_COLUMNS)
                writer.writeheader()
                writer.writerows(rows)
            counts = Counter(row["language_status"] for row in rows)
            print(f"{name}: {dict(sorted(counts.items()))}")
    except (OSError, ValueError, csv.Error) as error:
        raise SystemExit(str(error)) from error


if __name__ == "__main__":
    main()
