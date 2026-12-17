# Build the annotation sheet for the 390 eligible posts not in the open-coding sample.
import sys, numpy as np, pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
SEED = 2026
SPLIT = {"Alexa": 130, "Johnny": 130, "Rory": 65, "XH": 65}
TOPICS = ["Casting & Performance", "Overall Reception", "Storytelling & Craft",
          "Ethics & Controversy", "Anticipation & Engagement", "Publicity & Marketing"]
e = pd.read_csv("data/eligible_FROZEN.csv"); oc = pd.read_csv(sys.argv[1]); out = sys.argv[2]
pool = e[~e["Screen ID"].isin(oc["Post ID"])].copy()
assert len(pool) == sum(SPLIT.values()), (len(pool), sum(SPLIT.values()))
rng = np.random.default_rng(SEED)
# deal each film's posts out in proportion to each person's share (largest remainder), so film mix is ~equal per person
names = list(SPLIT); share = np.array([SPLIT[n] for n in names]) / len(pool)
alloc = {}
for m, g in pool.groupby("Movie"):
    raw = share * len(g); q = np.floor(raw).astype(int)
    for i in np.argsort(-(raw - q))[: len(g) - q.sum()]: q[i] += 1
    alloc[m] = q
# fix totals per person (rounding across films) by moving from over- to under-allocated within the biggest film
tot = sum(alloc.values()); diff = np.array([SPLIT[n] for n in names]) - tot
big = max(alloc, key=lambda m: alloc[m].sum())
while diff.any():
    i, j = int(np.argmax(diff)), int(np.argmin(diff)); alloc[big][i] += 1; alloc[big][j] -= 1; diff[i] -= 1; diff[j] += 1
parts = []
for m, g in pool.groupby("Movie"):
    idx = rng.permutation(g.index.to_numpy()); start = 0
    for n, k in zip(names, alloc[m]):
        parts.append(pool.loc[idx[start:start + k]].assign(Annotator=n)); start += k
a = pd.concat(parts).sort_values(["Annotator", "Movie", "Date (UTC)"])
assert a["Screen ID"].is_unique and len(a) == len(pool)
print(a.groupby("Annotator").size().to_dict()); print(pd.crosstab(a.Annotator, a.Movie))
F = "Arial"; H = Font(name=F, bold=True, color="FFFFFF"); HF = PatternFill("solid", fgColor="1F3A5F"); Y = PatternFill("solid", fgColor="FFF4C2")
wb = Workbook(); ws = wb.active; ws.title = "Annotation (390)"
cols = ["Movie", "Post ID", "Date", "Text", "Annotator", "Topic", "Possible screening miss?", "Notes"]
for i, c in enumerate(cols, 1):
    x = ws.cell(1, i, c); x.font = H; x.fill = HF; x.alignment = Alignment(wrap_text=True, vertical="center")
for r, row in enumerate(a.itertuples(index=False), 2):
    vals = [row.Movie, row._0, row._3, row._7, row.Annotator, None, None, None]
    for i, v in enumerate(vals, 1):
        v = ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v
        x = ws.cell(r, i, v); x.font = Font(name=F, size=10); x.alignment = Alignment(wrap_text=True, vertical="top")
        if isinstance(v, str) and v[:1] in "=+-@": x.data_type = "s"
        if i >= 6: x.fill = Y
n = len(a) + 1
dv = DataValidation(type="list", formula1='"' + ",".join(TOPICS) + '"', allow_blank=True); ws.add_data_validation(dv); dv.add(f"F2:F{n}")
dv2 = DataValidation(type="list", formula1='"Yes"', allow_blank=True); ws.add_data_validation(dv2); dv2.add(f"G2:G{n}")
for c, w in zip("ABCDEFGH", [13, 9, 16, 80, 10, 24, 12, 30]): ws.column_dimensions[c].width = w
ws.freeze_panes = "A2"; ws.auto_filter.ref = f"A1:H{n}"
rm = wb.create_sheet("Read me")
lines = [
 ("What this is", f"The {len(a)} eligible posts that were not in the 200-post open-coding sample. Together with the 200 (relabelled in the open-coding sheet's Final topic column) this covers all {len(e)} eligible posts."),
 ("Your block", "Filter Annotator to your name: Alexa 130, Johnny 130, Rory 65, XH 65. Posts were dealt out at random with the same film mix for everyone (seed 2026)."),
 ("Topic", "Pick exactly one topic from the dropdown, using the codebook in tab 4 of the tracker: main point first; if two topics are truly tied, use the agreed order and boundary rules."),
 ("Topics (exact names)", " | ".join(TOPICS)),
 ("Possible screening miss?", "Pick Yes if the post fails the eligibility rules (no reaction, not about the film, outlet/bot). Still give it your best topic; the group confirms misses later and they are logged and dropped."),
 ("Don't", "Don't sort, delete or retype Post IDs or text. Labels are matched back to posts by Post ID."),
]
for r, (k, v) in enumerate(lines, 1):
    rm.cell(r, 1, k).font = Font(name=F, bold=True); x = rm.cell(r, 2, v); x.font = Font(name=F, size=10); x.alignment = Alignment(wrap_text=True, vertical="top")
rm.column_dimensions["A"].width = 24; rm.column_dimensions["B"].width = 110
wb.save(out); a.to_csv("data/annotation_assignment_390.csv", index=False)
