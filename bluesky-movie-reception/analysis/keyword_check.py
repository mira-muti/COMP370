"""Keyword check: how many posts explicitly mention the controversy,
and how many of those were coded Ethics & Controversy?

Used in the Discussion ("of 35 posts ... only 14 were coded Ethics").
A rough proxy: the keyword lists below are ours and will miss posts
that refer to the controversy indirectly.

Usage:  python3 keyword_check.py data/annotations.csv data/eligible_FROZEN.csv
"""
import sys
import pandas as pd

KEYWORDS = {
    "The Drama": r"essay|shoot|columbine|borgli|controvers|problematic|gun violence|massacre",
    "Michael": r"allegation|abuse|accuser|molest|pedo|sanitiz|sanitis|whitewash|controvers|problematic|victim",
}
ETHICS = "Ethics & Controversy"

ann_path = sys.argv[1] if len(sys.argv) > 1 else "data/annotations.csv"
elig_path = sys.argv[2] if len(sys.argv) > 2 else "data/eligible_FROZEN.csv"

posts = pd.read_csv(ann_path).merge(pd.read_csv(elig_path), on="Screen ID")

for film, pattern in KEYWORDS.items():
    d = posts[posts["Movie"] == film]
    hit = d["Post text"].str.lower().str.contains(pattern, regex=True)
    print(f"\n{film}: {len(d)} posts")
    print(f"  mention a controversy term: {hit.sum()}")
    print(f"  of those, coded {ETHICS}: {(hit & (d['Topic'] == ETHICS)).sum()}")
    print(f"  {ETHICS} posts in total:   {(d['Topic'] == ETHICS).sum()}")
    print("  topics of the mentioning posts:")
    for topic, n in d[hit]["Topic"].value_counts().items():
        print(f"    {topic}: {n}")
