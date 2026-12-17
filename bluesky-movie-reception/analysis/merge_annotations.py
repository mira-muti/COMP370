"""Merge the final topic labels into data/annotations.csv for analysis.py.

Inputs (download both from Drive as .xlsx into data/):
  - Step 3 open-coding sheet: the 200 relabelled posts. Uses a column whose name contains "final"
    (e.g. "Final topic") if there is one, otherwise the "Topic" column.
  - Step 5 annotation sheet: the 390 posts, "Topic" column; rows marked "Possible screening miss? = Yes"
    are skipped (they are logged in removed_after_screening.csv).
Checks: every eligible post has exactly one topic, every topic is one of the 6 codebook names.
Usage: python3 merge_annotations.py "data/<open coding>.xlsx" "data/<annotation>.xlsx"
"""
import sys, re
import pandas as pd

TOPICS = ["Casting & Performance", "Overall Reception", "Storytelling & Craft",
          "Ethics & Controversy", "Anticipation & Engagement", "Publicity & Marketing"]

def canon(label):
    """Map spelling variants to the exact codebook name ("and" vs "&", case, spaces). Returns None if unknown."""
    if not isinstance(label, str) or not label.strip():
        return None
    key = re.sub(r"[^a-z]", "", label.lower().replace(" and ", "&"))
    for t in TOPICS:
        if re.sub(r"[^a-z]", "", t.lower()) == key:
            return t
    return None

def read_sheet(path, prefer_final):
    xl = pd.ExcelFile(path)
    for s in xl.sheet_names:
        d = pd.read_excel(xl, s, dtype=str)
        if "Post ID" in d.columns:
            d = d[d["Post ID"].fillna("").str.match(r"^S\d{4}$")]
            col = next((c for c in d.columns if prefer_final and "final" in str(c).lower()), "Topic")
            return d, col
    raise SystemExit(f"No sheet with a 'Post ID' column in {path}")

oc, oc_col = read_sheet(sys.argv[1], prefer_final=True)
an, an_col = read_sheet(sys.argv[2], prefer_final=False)
miss_col = next((c for c in an.columns if "miss" in str(c).lower()), None)
if miss_col:
    an = an[an[miss_col].fillna("").str.strip().str.lower() != "yes"]
print(f"open coding: {len(oc)} rows, topic column = '{oc_col}' | annotation: {len(an)} rows (after skipping misses)")

lab = pd.concat([oc[["Post ID", "Annotator", oc_col]].rename(columns={oc_col: "Raw"}).assign(Source="open coding (relabel)"),
                 an[["Post ID", "Annotator", an_col]].rename(columns={an_col: "Raw"}).assign(Source="annotation")])
lab["Topic"] = lab["Raw"].map(canon)

elig = pd.read_csv("data/eligible_FROZEN.csv")
ok = True
bad = lab[lab["Topic"].isna()]
if len(bad):
    ok = False; print(f"\n✗ {len(bad)} rows with a blank or unrecognised topic:"); print(bad[["Post ID", "Annotator", "Source", "Raw"]].to_string(index=False))
dup = lab[lab["Post ID"].duplicated(keep=False)]
if len(dup):
    ok = False; print(f"\n✗ {dup['Post ID'].nunique()} posts labelled more than once:"); print(dup.sort_values("Post ID")[["Post ID", "Annotator", "Source", "Raw"]].to_string(index=False))
missing = sorted(set(elig["Screen ID"]) - set(lab["Post ID"]))
if missing:
    ok = False; print(f"\n✗ {len(missing)} eligible posts with no label:", missing)
extra = sorted(set(lab["Post ID"]) - set(elig["Screen ID"]))
if extra:
    print(f"\n! {len(extra)} labelled posts not in the eligible set (removed or misses), ignored:", extra)
lab = lab[lab["Post ID"].isin(elig["Screen ID"])]

if ok:
    out = lab[["Post ID", "Topic", "Annotator", "Source"]].rename(columns={"Post ID": "Screen ID"})
    out.to_csv("data/annotations.csv", index=False)
    print(f"\n✓ {len(out)} posts, one topic each → data/annotations.csv")
    print(out["Topic"].value_counts().to_string())
else:
    print("\nFix the rows above in the sheets, re-download, and run again. annotations.csv was NOT written.")
