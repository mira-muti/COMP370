"""Build the public dataset (data/posts.csv) from the team's private working files.

The private inputs hold post text and author handles, so they are not in this
repository. This script is kept so the export itself is transparent: it shows
exactly which fields were published and how each derived column was computed.

Inputs (private):
    Step 2 - Eligibility Screening.xlsx   screening sheet, one tab per screener
    annotations.csv                       final topic per eligible post
    removed_after_screening.csv           posts removed during coding, with reasons

Usage:
    python3 data/export_public_dataset.py SCREENING.xlsx ANNOTATIONS.csv REMOVED.csv
"""
import re
import sys

import openpyxl
import pandas as pd

screening_path, annotations_path, removed_path = sys.argv[1:4]

# Read values (formulas evaluated) and hyperlinks (post links) from the same sheet.
values = openpyxl.load_workbook(screening_path, data_only=True)
links = openpyxl.load_workbook(screening_path)
rows = []
for name in values.sheetnames:
    if not name.startswith("Block"):
        continue
    ws_v, ws_l = values[name], links[name]
    header = [c.value for c in ws_v[1]]
    link_col = header.index("Link")
    for row_v, row_l in zip(ws_v.iter_rows(min_row=2), ws_l.iter_rows(min_row=2)):
        rec = {h: c.value for h, c in zip(header, row_v)}
        if not rec.get("Screen ID"):
            continue
        target = row_l[link_col].hyperlink.target if row_l[link_col].hyperlink else ""
        m = re.match(r"https://bsky\.app/profile/([^/]+)/post/([^/?#]+)", target)
        rec["at_uri"] = f"at://{m.group(1)}/app.bsky.feed.post/{m.group(2)}" if m else None
        rows.append(rec)
df = pd.DataFrame(rows)

# Exclusion category, as in Table 1 of the report: account rule first, then the
# reason the screener recorded, otherwise the first criterion marked as failed.
REASONS = {
    "Bot / feed / outlet / promo": "Bot / feed / outlet / promo account",
    "No reaction / bare mention": "Not about the film / no reaction",
    "Not about this film": "Not about the film / no reaction",
    "Not English": "Not English",
    "No text / unreadable": "No text / unreadable",
    "Duplicate": "Duplicate",
    "Other (see notes)": "Other",
}


def exclusion_category(r):
    if r["Eligible (auto)"] == "Y":
        return ""
    if r["Account decision (auto)"] == "Exclude all":
        return "Bot / feed / outlet / promo account"
    if pd.notna(r["Exclusion reason"]):
        return REASONS[r["Exclusion reason"]]
    if r["Bot, news feed, outlet or promo account?"] == "Y":
        return "Bot / feed / outlet / promo account"
    if r["Mostly English?"] == "N":
        return "Not English"
    if r["Duplicate?"] == "Y":
        return "Duplicate"
    if r["About this film, with a reaction?"] == "N":
        return "Not about the film / no reaction"
    raise ValueError(f"No exclusion category for {r['Screen ID']}")


df["exclusion_category"] = df.apply(exclusion_category, axis=1)

annotations = pd.read_csv(annotations_path)
removed_log = pd.read_csv(removed_path).set_index("Screen ID")["Reason"]
annotated = set(annotations["Screen ID"])
eligible = df["Eligible (auto)"] == "Y"
df["removed_on_second_review"] = (eligible & ~df["Screen ID"].isin(annotated)).map({True: "Y", False: ""})
df["removal_reason"] = [
    removed_log.get(sid, "Flagged as a screening miss during annotation") if flag == "Y" else ""
    for sid, flag in zip(df["Screen ID"], df["removed_on_second_review"])
]
df = df.merge(annotations[["Screen ID", "Topic", "Source"]], on="Screen ID", how="left")
df["final_eligible"] = df["Topic"].notna().map({True: "Y", False: "N"})

out = pd.DataFrame({
    "screen_id": df["Screen ID"],
    "film": df["Movie"],
    "created_utc": df["Date (UTC)"],
    "days_from_release": df["Days from US release"].astype("Int64"),
    "at_uri": df["at_uri"],
    "account_rule": df["Account decision (auto)"].fillna(""),
    "mostly_english": df["Mostly English?"].fillna(""),
    "about_film_with_reaction": df["About this film, with a reaction?"].fillna(""),
    "bot_or_outlet_account": df["Bot, news feed, outlet or promo account?"].fillna(""),
    "duplicate": df["Duplicate?"].fillna(""),
    "eligible_after_screening": df["Eligible (auto)"],
    "exclusion_category": df["exclusion_category"],
    "removed_on_second_review": df["removed_on_second_review"],
    "removal_reason": df["removal_reason"],
    "final_eligible": df["final_eligible"],
    "topic": df["Topic"].fillna(""),
    "topic_source": df["Source"].fillna(""),
}).sort_values("screen_id")

assert len(out) == 1585 and out["at_uri"].notna().all()
assert (out["final_eligible"] == "Y").sum() == 583
out.to_csv("data/posts.csv", index=False)
print("wrote data/posts.csv:", len(out), "posts,", (out["final_eligible"] == "Y").sum(), "final eligible")
