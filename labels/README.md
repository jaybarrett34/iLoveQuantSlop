# Human labels

Owner: Osamah. Step-by-step guide: `docs/TEAM.md`, section "Osamah".
Rubric: `src/ilqs/labels/rubric.md`.

## What these files are

Two lists of answers written by a person, which the project uses as the
"right answers" to grade the AI against.

- `review_scores.csv`: your scores for trade reviews written by the AI. The AI
  judge scores the same reviews with the same rubric, word for word, and we
  measure how often the two of you agree.
- `rag_questions.csv`: research questions you write, each with the notes in
  `corpus/notes/` that answer it. We use them to measure whether the search
  system finds the right notes.

The target is 20 rows in each file.

## How they get filled

Use the app's Labels tab. Every Save writes one row through the app's backend.
Do not edit the files by hand. If you ever must, run `uv run pytest tests/labels`
afterwards to check them.

Rules the backend follows on every save, so each save shows up in git as a
change to one line:

- one row per review or question; saving the same id again replaces that row;
- rows are kept sorted by id;
- line endings are LF (Unix), and quotes are only used when a cell has a comma;
- saving a row you did not change does nothing at all.

## review_scores.csv

Columns: `review_id, rater, setup_read, execution, rule_adherence, lesson_quality, overall, note, saved_at`.
Each score is a whole number from 1 to 5. `rater` is a lowercase name (for
example `osamah`). `saved_at` is the time of the save, in UTC, added by the backend.

## rag_questions.csv

Columns: `question_id, question, relevant_note_ids, rater, saved_at`.
`relevant_note_ids` is a list of note ids separated by `;`. A note id is a file
name in `corpus/notes/` without `.md`, for example
`82-the-15m-lean;88-the-cost-was-too-high`. Every id must exist.

## reviews_to_score.jsonl

The queue of AI trade reviews waiting for your score. Jay fills it from the
trade-review agent; it starts empty. One JSON object per line, matching
`ilqs.labels.schema.ReviewToScore`: `review_id`, `review` (the five review
fields), `trade` (anonymized facts only: side, prices, Central Time clock times,
exit reason, P&L in ticks; no account ids and no real dates) and `produced_by`.

## Checking and exporting

```bash
uv run pytest tests/labels -q   # valid files; the 20-row tests skip until done
make labels-check               # prints counts and any problem, in plain words
make labels-export              # writes results/labels_summary.json
```

`results/labels_summary.json` holds counts and the spread of scores per rubric
part. It is what the report's Results section quotes.
