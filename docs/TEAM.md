# Team guide

Who owns what, and exactly how to do it. Each section stands alone: read the
"Everyone" part once, then only your own section.

Project: "Can an LLM Read the Market?" (MIS 556, Group 8). App: iLoveQuantSlop.
Deadlines: real runs Mon Dec 1, presentation Thu Dec 3, final report and slides Dec 11.

## Everyone: one-time setup (macOS, about 15 minutes)

Open the Terminal app and paste these one block at a time.

1. Install Homebrew if you do not have it (skip if `brew --version` works):

   ```bash
   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
   ```

2. Install git and uv (uv installs Python and the project's packages for you):

   ```bash
   brew install git uv
   ```

3. Get the code. Jay must add your GitHub account to the repository first.

   ```bash
   cd ~ && git clone https://github.com/jaybarrett34/iLoveQuantSlop.git
   cd ~/iLoveQuantSlop
   uv sync --extra dev
   ```

4. Check that it works. This runs the whole test suite. Green means every
   line ends in dots and the summary says `passed` (some `skipped` is normal).

   ```bash
   uv run pytest -q
   ```

Every later session starts with:

```bash
cd ~/iLoveQuantSlop && git pull
```

### How to commit (everyone)

We use Conventional Commits: a type, a colon, then a short summary in plain words.
Types: `feat` (new feature), `fix` (bug fix), `docs` (writing), `test`, `chore`.

```bash
git status                      # see what you changed
git add <the files you changed>  # never add .env
git commit -m "docs(report): draft project goals section"
git push
```

If `git push` is rejected because someone else pushed first, run `git pull --rebase`
and then `git push` again. If git shows a conflict, stop and message Jay.

Never commit `.env`, API keys, or anything under `data_local/`.

### Who to ask

Jay for anything about the code, setup or git. Post in the group chat first so
others can see the answer. Paste the exact error text, not a screenshot of it.

---

## Jay: system design and build (lead)

**What you own.** Everything under `src/`, `app/`, `tests/`, `configs/`,
`strategies/` and `corpus/`, the real evaluation runs, the slides, and
merging everyone's work.

**Why it matters to the grade.** The AI Solutions and Results sections, the
demo, and every number in the report come from this code.

**Steps.**

1. Merge the build agents' work only after rerunning their checks:
   `uv run pytest -q`, `uv run ruff check`, `uv run ruff format --check`, `uv run mypy`.
2. Run the pilot, then the full evaluation, with real keys:
   `uv run ilqs eval run configs/pilot.yaml --provider claude` (then gemini, then the full config).
3. Commit `results/*.json` so Sruti can fill the report, and tell her which file is final.
4. Fill the review queue (`labels/reviews_to_score.jsonl`) with 20 trade
   reviews from the trade-review agent so Osamah can score them.
5. Export screenshots for the report appendix into `docs/report/figures/`.

**Done when.** `uv run pytest -q` is green, the full run has written
`results/<name>.json`, and `make check-report` passes after Sruti's last edit.

**Commit example.** `feat(eval): add full run results for claude and gemini`

---

## Camden: Gemini integration and runs

**What you own.** One file: [`src/ilqs/llm/providers/gemini.py`](../src/ilqs/llm/providers/gemini.py),
plus one dated line in [`docs/DECISIONS.md`](DECISIONS.md).

**Why it matters to the grade.** The study compares two model families. Without
Gemini there is no second model, no temperature experiment, and no
contamination comparison (Gemini and Claude have different training cutoffs).
Your name is on "Gemini integration and runs" in the contribution statement.

**Everything you need is in the file itself.** Open `gemini.py` and read its
top docstring. It explains, in plain English, the four things to implement,
which documentation pages to read, and which tests turn green. The file is
written so you cannot break the rest of the app while you work on it.

**Steps.**

1. Get a free Gemini API key at https://aistudio.google.com/apikey.
2. Put it in a file named `.env` at the top of the repo (this file is never committed):

   ```bash
   cd ~/iLoveQuantSlop
   echo 'GEMINI_API_KEY=paste-your-key-here' >> .env
   ```

3. Install the Gemini SDK:

   ```bash
   uv sync --extra gemini --extra dev
   ```

4. Implement the file, following its docstring. Work in small steps. After each
   step, run the offline tests (no key or network needed):

   ```bash
   ILQS_TEST_GEMINI=1 uv run pytest tests/llm/test_gemini.py -q
   ```

5. When those pass, run the real contract tests (uses a little free quota):

   ```bash
   ILQS_TEST_GEMINI=1 uv run --env-file .env pytest tests/llm -k gemini -q
   ```

6. Lint and type checks:

   ```bash
   uv run ruff check src/ilqs/llm && uv run ruff format --check src/ilqs/llm && uv run mypy
   ```

7. Run the pilot evaluation on Gemini:

   ```bash
   uv run --env-file .env ilqs eval run configs/pilot.yaml --provider gemini
   ```

8. Add one dated line to `docs/DECISIONS.md` with the exact Gemini model id
   you used and its knowledge cutoff as Google documents it, with the link.

**How you know you are done.** Steps 4 to 6 print only dots and `passed`
(no `failed`, no `error`), step 7 prints JSON lines ending in a `run_done`
event and creates a new folder under `artifacts/`, and step 8 is committed.

**Commit example.** `feat(llm): implement Gemini provider with JSON output and tool calls`

**Who to ask.** Jay. If a test fails, paste the last 30 lines of its output.

---

## Sruti: the final report

**What you own.** [`docs/report/report.md`](report/report.md),
[`docs/report/AI_ACKNOWLEDGEMENTS.md`](report/AI_ACKNOWLEDGEMENTS.md),
[`docs/report/references.md`](report/references.md), and images in
`docs/report/figures/`.

**Why it matters to the grade.** The report is graded on its own: six required
sections (Business Problem, Data, Project Goals, AI Solutions, Results, Team
Member Contributions), at least 6 pages of body before the appendix, 12 pt,
single spaced, 1 inch margins, and an acknowledgement of AI use as the
syllabus requires. The format check below enforces all of the format rules.

**One-time setup for the PDF build** (about 10 minutes, needs your Mac password):

```bash
brew install pandoc
brew install --cask basictex
eval "$(/usr/libexec/path_helper)"
sudo tlmgr update --self
sudo tlmgr install microtype xurl psnfss
uv pip install pdfplumber
```

**How the report is organized.** Every section of `report.md` starts with a
comment (between `<!--` and `-->`, never printed) that lists its SOURCES and a
target length. Three kinds of marker show what is left:

- `[TO WRITE: ...]` prose to write. The text inside says what to write.
- `[[...]]` a number or word to copy from a results file.
- `[TO APPROVE]` text the whole team must agree on.

**Steps.**

1. Build the reading list of what the code does, in plain English:

   ```bash
   make report-sources
   open docs/report/sources.md
   ```

2. Write the `[TO WRITE]` parts, section by section, from the sources named in
   each comment. Business Problem and Data are already drafted; edit them freely.
3. Build and check as you go (placeholders only warn here):

   ```bash
   make check-draft
   open docs/report/report.pdf
   ```

4. After Jay says the full run is final (Dec 2), copy each `[[...]]` number from
   the results file named in the comment. Keep the n and the interval. Never
   type a number from memory, and never ask an AI tool to compute one.
5. Ask each teammate to add their own AI use to `AI_ACKNOWLEDGEMENTS.md` (the
   section "Filled in by each team member") and to approve the Team Member
   Contributions statement in the group chat. Then delete the `[TO APPROVE]` marker.
6. Final check:

   ```bash
   make check-report
   ```

**How you know you are done.** `make check-report` ends with
`report check passed`. If it fails, each line starting `error:` says what to
fix in plain words, for example `body has 5 pages before the Appendix; at
least 6 are required`.

**Commit example.** `docs(report): write results section from full run`

Commit `report.md` and the other source files, not `report.pdf` (it is rebuilt
from the source and is ignored by git). Submit the PDF itself on D2L.

**Who to ask.** Jay for what the code does or where a number lives; the whole
team for the contribution statement.

---

## Osamah: human ratings and research questions

**What you own.** The two label files, [`labels/review_scores.csv`](../labels/review_scores.csv)
and [`labels/rag_questions.csv`](../labels/rag_questions.csv). You fill them
through the app's **Labels** tab, never by hand. Plain-English guide:
[`labels/README.md`](../labels/README.md). The rubric you score with:
[`src/ilqs/labels/rubric.md`](../src/ilqs/labels/rubric.md).

**Why it matters to the grade.** Your labels are the ground truth for two
results. Your 20 review scores are compared with the AI judge's scores on the
same reviews (the judge reads the exact same rubric), which tells us whether an
AI judge can be trusted. Your 20 research questions measure how well the
retrieval system finds the right notes. Without them those two results are empty.

**Steps.**

1. Read the rubric once (10 minutes). Score the review, not the trade.
2. Start the app (Jay will confirm the start command once the app is merged;
   until then ask him to run it on his laptop with you):

   ```bash
   brew install node
   cd ~/iLoveQuantSlop/app && npm install && npm run dev
   ```

3. Open the **Labels** tab, then **Review scores**. For each review: read it,
   pick 1 to 5 on each of the five scales, add a short note if useful, and press
   **Save and next**. Do 20.
4. Switch to **Research questions**. For each one: write a question a trader
   might ask, tick every note that answers it, and press **Save and next**.
   Do 20. Good questions are specific ("Does trading the first 15 minutes after
   the open pay after costs?"), not yes or no trivia.
5. Press **Export** to write `results/labels_summary.json`.
6. Do not use AI tools to choose scores or write the questions. Your labels are
   the independent human reference.

**How you know you are done.**

```bash
cd ~/iLoveQuantSlop
uv run pytest tests/labels -q
make labels-check
```

Green means `passed` with no `skipped` for the "reaches target rows" tests
(they skip with a message like `reviews has 12 of 20 rows` until you finish),
and `make labels-check` prints `"complete": true`.

**Commit example.** `feat(labels): add 20 review scores and 20 research questions`

```bash
git add labels/review_scores.csv labels/rag_questions.csv results/labels_summary.json
git commit -m "feat(labels): add 20 review scores and 20 research questions"
git push
```

**Who to ask.** Jay for the app or git. For what a rubric anchor means, use your
own judgment and write your reasoning in the note: that is the point of a human rater.
