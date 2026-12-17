# %% [markdown]
# # COMP 370 Project 2 — analysis
# Run top to bottom (VS Code: "Run Cell" on each `# %%`, or `python3 analysis.py`).
# Sections: 1 setup · 2 eligible dataset · 3 coverage · 4 topic distribution
#           5 TF-IDF · 6 LLM summary prompts
# Sections 4–6 need the finished annotation file (step 5). Until then they run on
# DEMO labels so you can see the output format; DEMO output is never saved as a result.

# %% 1. Setup
from pathlib import Path
import re
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.feature_extraction.text import TfidfVectorizer, ENGLISH_STOP_WORDS

HERE = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()
DATA, FIGS, PROMPTS = HERE / "data", HERE / "figures", HERE / "llm_prompts"
for d in (DATA, FIGS, PROMPTS):
    d.mkdir(exist_ok=True)

SCREENING_XLSX = DATA / "Step 2 - Eligibility Screening.xlsx"   # download from Drive as .xlsx
ANNOTATION_CSV = DATA / "annotations.csv"   # step 5 output: columns Screen ID, Topic
FROZEN = True   # set True once the group has frozen the dataset (no more Discuss rows)

FILMS = ["The Drama", "Michael", "Faces of Death"]
RELEASE = {"The Drama": "2026-04-03", "Faces of Death": "2026-04-10", "Michael": "2026-04-24"}  # US theatrical
# Colors: validated categorical palette (light mode). Line styles = second encoding for print/greyscale.
COLOR = {"The Drama": "#257de0", "Michael": "#f47230", "Faces of Death": "#00b894"}
STYLE = {"The Drama": "-", "Michael": "--", "Faces of Death": ":"}
INK, INK2, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": INK2,
                     "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 150})

# %% 2. Eligible dataset (from the screening sheet)
def load_screening(path=SCREENING_XLSX):
    """All 1,585 posts with their screening answers, from the four block tabs."""
    xl = pd.ExcelFile(path)
    blocks = [s for s in xl.sheet_names if s.startswith("Block")]
    df = pd.concat([pd.read_excel(xl, s).assign(Block=s) for s in blocks], ignore_index=True)
    return df[df["Screen ID"].notna()].reset_index(drop=True)

posts = load_screening()
ELIG = "Eligible (auto)"
eligible = posts[posts[ELIG] == "Y"].copy()
# Posts dropped after screening (found during open coding / annotation), with reasons, in data/removed_after_screening.csv
REMOVED_CSV = DATA / "removed_after_screening.csv"
removed = pd.read_csv(REMOVED_CSV) if REMOVED_CSV.exists() else pd.DataFrame(columns=["Screen ID"])
already_n = set(removed["Screen ID"]) - set(eligible["Screen ID"])
if already_n: print("note: removed-list IDs already marked N in the screening sheet:", sorted(already_n))
eligible = eligible[~eligible["Screen ID"].isin(removed["Screen ID"])]
print(f"{len(removed)} posts removed after screening")
undecided = posts[posts[ELIG].isna() | (posts[ELIG] == "Discuss")]
print(f"{len(posts)} posts screened · {len(eligible)} eligible · {len(undecided)} still Discuss/blank")
if FROZEN:
    assert len(undecided) == 0, "Resolve all Discuss rows before freezing"
out = DATA / ("eligible_FROZEN.csv" if FROZEN else "eligible_PROVISIONAL.csv")
eligible.to_csv(out, index=False)
print("saved", out.name)

# %% 3. Coverage (how much eligible discussion each film got)
acct_excl = posts["Account decision (auto)"] == "Exclude all"
cov = pd.DataFrame({
    "Raw posts": posts.groupby("Movie").size(),
    "Excluded by account rule": posts[acct_excl].groupby("Movie").size(),
    "Screened individually": posts[~acct_excl].groupby("Movie").size(),
    "Eligible posts": eligible.groupby("Movie").size(),
    "Unique accounts (eligible)": eligible.groupby("Movie")["Author"].nunique(),
}).reindex(FILMS).fillna(0).astype(int)
cov["Eligibility rate (individually screened)"] = (cov["Eligible posts"] / cov["Screened individually"]).round(3)
cov["Posts per account"] = (cov["Eligible posts"] / cov["Unique accounts (eligible)"]).round(2)
cov["Share before release"] = eligible.groupby("Movie")["Days from US release"].apply(lambda s: (s < 0).mean()).reindex(FILMS).round(3)
total = cov.select_dtypes("int").sum()
cov = pd.concat([cov, total.to_frame("Total").T]).astype({c: "Int64" for c in total.index})
print(cov.to_string())
cov.to_csv(FIGS / "table_coverage.csv")

# Figure: eligible posts per day, aligned on each film's US release day
days = np.arange(-14, 14)
daily = (eligible.groupby(["Movie", "Days from US release"]).size()
         .unstack(0).reindex(days).fillna(0).reindex(columns=FILMS))
fig, ax = plt.subplots(figsize=(6.6, 2.6))  # ~ AAAI full width; use 3.3in wide for one column
ax.grid(axis="y", color=GRID, linewidth=0.6); ax.set_axisbelow(True)
ax.axvline(0, color=INK2, linewidth=0.8)
ax.text(0.3, daily.values.max() * 0.55, "US release\n(day 0)", color=INK2, fontsize=7.5, va="top")
for f in FILMS:
    ax.plot(days, daily[f], STYLE[f], color=COLOR[f], linewidth=2, label=f"{f} (n={int(daily[f].sum())})")
ax.set_xlabel("Days from US release"); ax.set_ylabel("Eligible posts per day")
ax.set_xlim(-14, 13); ax.set_ylim(0, None)
ax.legend(frameon=False, fontsize=8, loc="upper left")
fig.tight_layout(); fig.savefig(FIGS / "fig_coverage_daily.pdf"); fig.savefig(FIGS / "fig_coverage_daily.png", dpi=200)
plt.close(fig)
daily.to_csv(FIGS / "table_coverage_daily.csv")

# %% 4. Topic distribution (needs annotations.csv from step 5)
DEMO = not ANNOTATION_CSV.exists()
if DEMO:
    print("\nNo annotations yet → DEMO labels (random, for checking code only)")
    rng = np.random.default_rng(0)
    ann = eligible[["Screen ID"]].assign(Topic=rng.choice(["Topic A", "Topic B", "Topic C", "Topic D"], len(eligible)))
else:
    ann = pd.read_csv(ANNOTATION_CSV)[["Screen ID", "Topic"]]
data = eligible.merge(ann, on="Screen ID", how="inner")
missing = set(eligible["Screen ID"]) - set(data["Screen ID"])
if not DEMO:
    assert not missing, f"{len(missing)} eligible posts have no topic"
    assert data["Screen ID"].is_unique, "a post has more than one topic"

counts = pd.crosstab(data["Topic"], data["Movie"]).reindex(columns=FILMS).fillna(0).astype(int)
counts["All films"] = counts.sum(axis=1)
props = counts / counts.sum()             # denominator = eligible posts of that film
counts = counts.sort_values("All films", ascending=False); props = props.loc[counts.index]
print(counts.to_string()); print((props * 100).round(1).to_string())

def plot_topics(props, counts, path):
    """Small multiples: one panel per film, same topic order, share of that film's posts."""
    topics = list(props.index)[::-1]
    fig, axes = plt.subplots(1, 3, figsize=(6.6, 0.35 * len(topics) + 0.9), sharey=True)
    for ax, f in zip(axes, FILMS):
        v = props.loc[topics, f] * 100
        ax.barh(topics, v, color=COLOR[f], height=0.6)
        for y, (val, n) in enumerate(zip(v, counts.loc[topics, f])):
            ax.text(val + 1, y, f"{val:.0f}%", va="center", fontsize=7, color=INK)
        ax.set_title(f"{f} (n={counts[f].sum()})", fontsize=9, color=INK, loc="left")
        ax.set_xlim(0, max(60, props[FILMS].values.max() * 100 + 12)); ax.set_xticks([])
        ax.spines["bottom"].set_visible(False)
    fig.tight_layout(); fig.savefig(path.with_suffix(".pdf")); fig.savefig(path.with_suffix(".png"), dpi=200)
    plt.close(fig)

tag = "DEMO_" if DEMO else ""
plot_topics(props, counts, FIGS / f"{tag}fig_topics_by_film")
counts.to_csv(FIGS / f"{tag}table_topic_counts.csv"); props.round(4).to_csv(FIGS / f"{tag}table_topic_shares.csv")

# %% 5. TF-IDF: top 10 words per topic
# Method: each topic = one document (all its posts joined). TF-IDF then rewards words
# frequent in that topic but rare in the others. Write this choice in Methods.
# Words removed (YOUR call, edit the list): English stop words, URLs, @handles,
# numbers, and the film titles / main names, which appear in almost every post.
TITLE_WORDS = {"drama", "michael", "faces", "death", "film", "movie", "movies", "films",
               "zendaya", "pattinson", "robert", "jaafar", "jackson",
               "thedrama", "facesofdeath", "michaelmovie", "michaelthemovie", "michaeljackson"}  # title hashtags
def clean(text):
    text = str(text).lower()
    text = re.sub(r"https?://\S+|\S+\.\S+/\S*|www\.\S+", " ", text)   # links
    text = re.sub(r"@\S+", " ", text)                                  # mentions
    text = text.replace("#", " ")                                      # keep hashtag words
    return text

def top_tfidf(data, k=10):
    docs = data.groupby("Topic")["Post text"].apply(lambda s: " ".join(clean(t) for t in s))
    vec = TfidfVectorizer(stop_words=list(ENGLISH_STOP_WORDS | TITLE_WORDS),
                          token_pattern=r"(?u)\b[a-z][a-z']+\b", sublinear_tf=True)
    X = vec.fit_transform(docs.values); vocab = np.array(vec.get_feature_names_out())
    rows = {}
    for i, topic in enumerate(docs.index):
        row = X[i].toarray().ravel(); idx = row.argsort()[::-1][:k]
        rows[topic] = [f"{vocab[j]} ({row[j]:.2f})" for j in idx]
    return pd.DataFrame(rows).T.set_axis(range(1, k + 1), axis=1)

tfidf = top_tfidf(data)
print(tfidf.to_string())
tfidf.to_csv(FIGS / f"{tag}table_tfidf_top10.csv")

# %% 6. LLM topic summaries — prompt files
# The assignment allows an LLM to summarize each topic. This writes one prompt per
# topic; paste it into the LLM, save the answer, and record model + date + the prompt
# (in the AI-use log). Humans check each summary against the posts.
PROMPT = """You are helping summarize a manually annotated topic from Bluesky posts about three 2026 films (The Drama, Michael, Faces of Death).
Topic name: {topic}
Human-written definition: {definition}
Below are {n} posts that human annotators assigned to this topic (post text only, one per line).
Write a 3-4 sentence summary of what people say in this topic. Mention differences between the films only if they are clear in the posts. Do not invent details that are not in the posts.

{posts}"""
DEFINITIONS = {
    "Ethics & Controversy": (
        "moral, social or political objections or debates connected to the film: "
        "the director's past conduct, whether the school-shooting premise is "
        "exploitative or harmful, the biopic leaving out or sanitizing the "
        "allegations against MJ, race and representation, harm to affected "
        "communities."
    ),
    "Casting & Performance": (
        "the actors. The quality of a performance, how someone portrays a "
        "character or a real person (likeness, voice, movement), awards talk "
        "about actors, or whether someone was right for the role."
    ),
    "Storytelling & Craft": (
        "what the film contains and how well it's made: plot, premise, genre "
        "and tone, the twist (including spoiler warnings and advice on whether "
        "to know it), characters, themes, ending, script, direction, editing, "
        "cinematography, score, makeup and costumes within the film, pacing "
        "and length."
    ),
    "Publicity & Marketing": (
        "reactions to how the film is promoted, covered or sold or posts about "
        "the marketing not matching the film - trailers, posters, clips, "
        "interviews, the press tour, premieres and red-carpet looks, marketing "
        "strategy (including the secrecy around the twist), media and critics' "
        "coverage, box office."
    ),
    "Anticipation & Engagement": (
        "the poster's own expectations, plans and moviegoing experience: "
        "excitement or reluctance to see it, plans to watch, \"seated for…\", "
        "reasons to see it based on the cast or the creators' past work, "
        "anecdotes from the screening, personal connections, fan activities."
    ),
    "Overall Reception": (
        "a verdict on the whole film: liked or disliked it, a rating, a "
        "recommendation, an overall emotional response (laughed, cried, "
        "obsessed), or how it met expectations, with no single aspect as the "
        "focus."
    ),
}   # fill from the codebook: {"Topic name": "definition", ...}
SAMPLE_PER_TOPIC = 40   # cap so the prompt stays short; state this number in Methods
for topic, g in data.groupby("Topic"):
    g = g.sample(min(SAMPLE_PER_TOPIC, len(g)), random_state=370)
    lines = "\n".join(f"- [{m}] {re.sub(r'\s+', ' ', str(t))}" for m, t in zip(g["Movie"], g["Post text"]))
    p = PROMPT.format(topic=topic, definition=DEFINITIONS.get(topic, "(add from codebook)"), n=len(g), posts=lines)
    (PROMPTS / f"{tag}{re.sub(r'[^A-Za-z0-9]+', '_', topic)}.txt").write_text(p, encoding="utf-8")
print("prompts written to", PROMPTS)
