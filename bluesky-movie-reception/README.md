# How was *The Drama* talked about on Bluesky?

A topic analysis of 1,585 Bluesky posts about three April 2026 releases (A24's *The Drama*, *Michael* and *Faces of Death*), built on a fully hand-screened, hand-annotated dataset.

**Course:** COMP 370, Introduction to Data Science (McGill University, Fall 2026) · **Team of four** · **Grade: 94/100**
**Report:** [`report/report.pdf`](report/report.pdf)

## Key findings

- ***The Drama* was the most visible film, and the most varied.** It drew 331 eligible posts, about 2× *Michael* and 3.7× *Faces of Death*, yet no topic exceeded 30% of its discussion. It was discussed slightly more for its story and twist (27.5%) than for its stars (23.9%).
- **Its controversy was raised far more often than it was the point.** Of 35 posts that explicitly mention the director's essay or the school-shooting premise, only 14 were coded as ethical objections. Ethics & Controversy stayed a minority topic (14.8%) even though it won every tie in our coding rules.
- **Each comparison film had a single frame.** 57.4% of *Michael* posts were about Jaafar Jackson's performance; *Faces of Death* was discussed as an event to attend (26.7% Anticipation & Engagement, and the highest pre-release share, 42%).
- **Pre-release buzz would have understated *The Drama*.** Only 27% of its discussion came before release. Counting pre-release posts alone shrinks its lead over *Faces of Death* from 3.7× to 2.3×. That matters because studies that forecast box office from pre-release chatter would miss it.

![Topic shares within each film](results/figures/fig_topics_by_film.png)

## Pipeline

```mermaid
flowchart LR
    A["Bluesky searchPosts<br/>3 queries · 28-day windows"] --> B["1,585 unique posts<br/>(deduplicated by AT URI)"]
    B --> C["Manual screening<br/>4 screeners · 5 criteria"]
    C --> D["615 eligible"]
    D --> E["Second review<br/>32 removed"]
    E --> F["583 final posts"]
    F --> G["Open coding (200)<br/>→ 6-topic codebook"]
    G --> H["Annotation of all 583<br/>κ = 0.86 agreement check"]
    H --> I["Topic shares · TF-IDF ·<br/>LLM summaries · timelines"]
```

## Data collection

Collecting the data was most of the work, and most of the decisions that shape the results were made here.

**Retrieval.** Posts were pulled from Bluesky's `app.bsky.feed.searchPosts` endpoint (`lang=en`, `sort=latest`, 100 per page) within a 28-day UTC window around each film's US release (days −14 to +13). The collector follows pagination cursors, deduplicates by AT URI, validates every timestamp against the window, and appends a row to [`collection_log.csv`](collection/collection_log.csv) on every run.

**Handling truncation.** Each run was capped at five pages of results. When a run hit the cap before pagination ended, the window was split into smaller, non-overlapping segments and re-collected until **every segment reached the end of pagination** (five segments for *The Drama*, four for *Michael*). The log shows each step, including the runs that came back incomplete.

| Film | Query | Window (UTC) | Posts |
|---|---|---|---:|
| *The Drama* | `"The Drama" Zendaya` | Mar 20 – Apr 17 | 926 |
| *Michael* | `"Michael" "Jaafar Jackson"` | Apr 10 – May 8 | 424 |
| *Faces of Death* | `"Faces of Death" movie` | Mar 27 – Apr 24 | 235 |
| **Total** | | | **1,585** |

**Manual screening.** Keyword search returns many posts that mention a film without discussing it, so every post was screened by hand. The corpus was split into four blocks with the same film mix, one per screener, against five criteria: mostly English, about the 2026 film, expressing a reaction *in the post text itself* (links were not followed), written by an individual, and not a duplicate. Two decisions mattered most:

- **Accounts, not just posts.** 11 accounts that posted only news or promotion were excluded wholesale (288 posts). Critics and fan accounts were screened post by post, and personal-name handles counted as individuals even when they wrote for a publication.
- **An audit trail for late removals.** After the dataset was frozen, posts found ineligible during coding were never edited out of the screening sheet. They went into a removal log with a reason (32 posts), and posts in the open-coding sample were replaced by random draws from the same film.

| Stage | Posts | % of collected |
|---|---:|---:|
| Total collected | 1,585 | 100.0% |
| Bot / feed / outlet / promo account | 499 | 31.5% |
| Not about the film / no reaction | 415 | 26.2% |
| Not English | 29 | 1.8% |
| No text / unreadable | 19 | 1.2% |
| Duplicate | 6 | 0.4% |
| Other | 2 | 0.1% |
| Eligible after screening | 615 | 38.8% |
| Removed on second review | 32 | 2.0% |
| **Final dataset** | **583** | **36.8%** |

Lingua language detection flagged likely non-English posts to support, not replace, the human screening.

## Topic coding

- **Open coding:** a random sample of 200 eligible posts (seed 370, stratified by film), 50 per person, labelled independently before the labels were reconciled into a codebook. The categories came from the posts, not from a preset list.
- **Six topics:** Casting & Performance, Storytelling & Craft, Overall Reception, Ethics & Controversy, Anticipation & Engagement and Publicity & Marketing, each with a definition, boundary rules and an example (Table 2 of the report).
- **Rules:** one topic per post, assigned by its main point; a fixed order only breaks true ties. Ethics & Controversy is defined narrowly: the post must object on moral grounds, not just mention a controversy.
- **Agreement:** two annotators independently labelled the same 30 posts and agreed on 27 (Cohen's κ = 0.86).
- **Characterization:** TF-IDF with each topic pooled into one document, plus LLM summaries of up to 40 sampled posts per topic, each checked against the posts before use.

## Results

![Daily eligible posts per film](results/figures/fig_coverage_daily.png)

| Topic | *The Drama* | *Michael* | *Faces of Death* |
|---|---:|---:|---:|
| Casting & Performance | 23.9% | **57.4%** | 7.8% |
| Storytelling & Craft | **27.5%** | 16.0% | **34.4%** |
| Overall Reception | 16.6% | 6.8% | 17.8% |
| Ethics & Controversy | 14.8% | 13.0% | 5.6% |
| Anticipation & Engagement | 11.2% | 3.7% | 26.7% |
| Publicity & Marketing | 6.0% | 3.1% | 7.8% |
| *Posts* | *331* | *162* | *90* |

All tables are in [`results/tables/`](results/tables/).

## Repository layout

```
collection/   Bluesky collector, segmented re-collection, merging, verification,
              language flagging, run log and collection notes
data/         posts.csv: all 1,585 post IDs with screening decisions and topic labels
              hydrate.py: rebuilds post text from the IDs via Bluesky's public API
              export_public_dataset.py: how posts.csv was produced from the private sheets
analysis/     analysis.py (coverage, topic distribution, TF-IDF, LLM prompts),
              merge_annotations.py (validates and merges labels), keyword_check.py,
              build_annotation.py (randomised, film-balanced annotation assignment)
results/      figures and tables used in the report
report/       final report (AAAI format)
```

## Data and ethics

`data/posts.csv` publishes every collected post's **AT URI**, film, timestamp, each screening decision, the exclusion reason and the final topic, but **no post text or handles**. This follows the usual practice for sharing social media data: other people's posts aren't ours to republish, some of these posts discuss sensitive subjects, and authors can delete posts, which a static copy would override. `data/hydrate.py` rebuilds the text of every post that still exists:

```bash
pip install pandas scikit-learn matplotlib
python3 data/hydrate.py --final-only   # writes data/posts_hydrated.csv (git-ignored)
```

## Limitations

- The three queries are not equally restrictive. Requiring a lead actor's name (*Zendaya*, *Jaafar Jackson*) may raise the share of performance-focused posts, especially for *Michael*.
- Requiring a reaction in the post text excludes link-only shares, which likely lowers the share of Publicity & Marketing.
- The agreement check covered 30 posts from one film; each post was otherwise labelled by a single annotator.
- *Faces of Death*'s smallest topics rest on 5–7 posts, so their percentages are unstable.

## Team

Mira Muti, Yuxuan Zhao, Alexa Li Kam Wa and Johnny Weng Lin.

**My role (Mira Muti):** set the eligibility rules and account-level decisions, designed the screening workflow and split the corpus across screeners, screened 396 posts, drew the open-coding sample and replacements, led the reconciliation into the codebook, built the annotation sheets, annotated 129 posts, kept the removal log, built the label-merging and keyword-check scripts (with Claude), wrote the Discussion and assembled the final report.

Yuxuan Zhao built the collection pipeline in `collection/`. Johnny Weng Lin ran the final analysis and the consistency check. Alexa Li Kam Wa built the annotation tracker. Full contributions are in Section 6 of the report. AI tools used in the project are disclosed in Section 7; parts of the analysis code were written with Claude.
