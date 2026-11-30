---
title: "Can an LLM Read the Market?"
subtitle: "MIS 556 Generative AI for Business, Final Report, Group 8"
author:
  - Jay Barrett
  - Camden Barner
  - Sruti Bandlamuri
  - Osamah Ba Hamid
date: "December 11, 2026"
---

<!--
HOW THIS FILE WORKS (for Sruti; HTML comments never reach the PDF)

- Your full guide is docs/TEAM.md, section "Sruti".
- Build the PDF: `make report`. Check a draft: `make check-draft` (placeholders
  only warn). Final check: `make check-report` (fails while any remain).
- `make report-sources` writes docs/report/sources.md: every `Report:` note in
  the code, grouped by package, plus every results file name the code writes.
- Every section starts with a comment that lists its SOURCES and a TARGET length.
  "Report: section in X" means the plain-English `Report:` paragraph in the
  docstring of file X.
- Result files (written by `uv run ilqs eval run configs/<name>.yaml`):
  results/<name>.json holds every test of one run as a list `tests` of panels
  (net_skill, calibration, self_consistency, framing, contamination,
  strategy_comparison, volatility, gbm_baseline), each with n, estimate, ci,
  p_value and p_holm. results/<name>.md is the same run as readable tables.
  results/agreement.json is judge versus human agreement.
  results/labels_summary.json is Osamah's label counts (Labels tab, Export).
  Every number comes from one of these files. Never type a number from
  memory, and never let an AI tool compute one.
- [TO WRITE: ...] marks prose still to write; the text inside says what to
  write. [[...]] marks a number or word to copy from a results file.
  [TO APPROVE] marks text the whole team must agree on.
- Length: 12 pt single spaced is about 500 words per page. The body needs at
  least 6 full pages, so aim for about 3,600 words.
- Style (docs/STYLE.md): short sentences, no em dashes, "about" not "~",
  every number states its n and its interval where one exists.
- Each member checks the spelling of their own name in the title block.
-->

# Business Problem

<!--
SOURCES: docs/PRD.md sections 1 and 2; docs/PLAN.md;
corpus/notes/05-topstep-constraints.md; Report: section in
src/ilqs/core/models.py (InstrumentSpec: tick size and value).
TARGET: about 450 words. Status: drafted, edit freely.
-->

Retail futures traders now have easy access to large language models (LLMs). Shown a chart, a chat assistant will readily say what it thinks happens next. For a trader the business question is simple: should those calls change what you do with real money? An answer that is right slightly more than half the time can still lose money, because every trade pays commissions and the bid-ask spread. A call is only worth acting on if it beats a coin flip after those costs.

The stakes are concrete for the traders this project studies. Many retail traders do not trade their own capital. They trade evaluation accounts at proprietary trading firms such as Topstep, where they must hit a profit target without breaking a daily loss limit, a maximum position size and a rule to be flat before the close. A losing edge does not just cost money in these accounts. It ends the evaluation and costs the fee. A tool that makes a trader more confident without making them more accurate is worse than no tool.

We study one instrument, the CME Micro E-mini Nasdaq-100 future (MNQ). One tick is 0.25 index points and is worth $0.50 per contract (CME Group, n.d.). We charge a cost of 2.77 ticks per round turn, about $1.39 per contract. This is the cost assumption used in the trade-tape research that this project builds on (Barrett, 2026).

The question splits into two parts. First, can an LLM read the market: do its directional calls on one-minute MNQ data beat a paired coin flip after costs, and are its stated confidences honest? Second, if prediction is not where the value is, what can an LLM safely do for a trader? Our hypothesis for the second part is that the value lies in the work around a trade, not in the call itself. That work is turning a plain-English idea into a testable strategy, replaying it on past data, reviewing closed trades, and retrieving what earlier research already found.

This matters beyond one trader. A prop firm, a broker or a fintech company deciding whether to ship an AI assistant needs the same evidence. If the calls do not beat a coin, an assistant that presents them as advice is a misinformation and liability risk. If they do beat a coin, the firm still needs to know how often the model is overconfident and whether its answers change with the way the data is shown. Both outcomes are useful. A clear negative result tells a firm where not to spend money.

Our midterm framed the test as "2025 to 2026 is held out and after the models' training cutoffs". That is no longer true for current models. The Data section explains how we corrected it, and how the correction made the contamination test stronger.

# Data

<!--
SOURCES: docs/PRD.md sections 4.1 and 5; docs/DECISIONS.md; Report: sections
in src/ilqs/data/*.py and src/ilqs/core/models.py.
RESULTS: n per split from results/<name>.json for the full run.
TARGET: about 550 words. Status: drafted; fill the [[...]] slots.
-->

**Market data.** Our main source is Databento's CME Globex one-minute OHLCV bars (open, high, low, close and volume per minute) for MNQ from January 3, 2021 to December 31, 2025 (Databento, 2026). The raw file has about 1.77 million rows, because it lists each contract month separately. We build one continuous front-month series by choosing, each day, the contract with the most volume, and we ratio-adjust prices only near the roll dates so that a roll does not look like a price jump. All timestamps are stored in UTC and converted to US Central Time for session rules. The regular session runs from 08:30 to 15:00 CT.

**Post-cutoff data.** For 2026 we pulled one-minute MNQ bars through the ProjectX Gateway API that Topstep uses (ProjectX, n.d.). This adds about 68,000 bars from August 3 to October 9, 2026.

**Trade data.** The lead's own trading history has 1,072 fills, which pair into [[n round-trip trades, from the trade pairing]] round-trip trades. The raw file contains account ids, so it is anonymized before any model sees it: account ids are dropped and timestamps are shifted. Anonymized trades go only to Claude, never to the Gemini free tier, because Google may use free-tier inputs to improve its products.

**Research notes.** The retrieval corpus is the set of research notes from trade-tape, an earlier open-source project by the same author (MIT license). There are 107 markdown notes covering market microstructure, validation methods, prop-firm rules and many tested and rejected trading ideas (Barrett, 2026).

**Windows and labels.** An evaluation example is a window: the bars up to and including a decision time, plus backward-looking features such as moving averages, ATR, VWAP and the prior day's high and low. We draw decision times with a seeded, stratified sample across year, time of day and volatility tercile, so that no single regime dominates. The label is the direction of the move over the next horizon, net of cost, and it is computed only from bars strictly after the decision time. Labels are stored apart from windows, so the code that builds prompts cannot see them. A test proves that no bar after the decision time ever reaches a prompt.

**Splits.** Development is 2021 to 2024, holdout is 2025, and post-cutoff is August to October 2026. The final sample sizes are [[n windows per split, from results/<name>.json]].

**Correcting the midterm framing.** The midterm assumed 2025 and 2026 were after both models' training cutoffs. For the models available in December 2026 that is false. Claude's training cutoff is [[Claude model id and cutoff, from docs/DECISIONS.md]] (Anthropic, 2026a), so every Databento bar is before its cutoff and only the 2026 ProjectX bars are after it. Gemini's knowledge cutoff is [[Gemini model id and cutoff, from Camden's line in docs/DECISIONS.md]] (Google, 2026a). If it falls before 2025, the same 2025 windows are after the cutoff for Gemini and before it for Claude. Same windows, same prompts, opposite contamination status. That gives a difference-in-differences test of whether a model is recalling prices rather than reading them.

**Licensing and privacy.** Databento and ProjectX data are used under their providers' terms and are never committed to the repository. Only aggregate results are shared. The trade-tape notes are reused under their MIT license with attribution.

# Project Goals

<!--
SOURCES: docs/PRD.md sections 1, 2 and 4.7; configs/*.yaml (sample sizes,
alpha); Report: sections in src/ilqs/eval/config.py. TARGET: about 350 words.
-->

[TO WRITE: one paragraph that states the research question in one sentence ("Do an LLM's directional calls on one-minute MNQ data beat a paired coin flip after costs?") and explains why a coin flip on the same windows, charged the same 2.77 tick cost, is the fair benchmark.]

[TO WRITE: the five headline tests, one or two sentences each, and what counts as success for each, as decided before seeing results. Net skill: hit rate and P&L after costs beat the paired coin. Calibration: stated confidence matches how often the model is right. Self-consistency: asked several times, the model gives the same answer. Framing: the answer does not change when the same data is shown as a table, as prose or as indicators. Contamination: accuracy does not jump on data the model may have seen in training. Say each test uses a one-sided 0.05 level, Holm-corrected across the five.]

[TO WRITE: one short paragraph on the system goals: a desk where the assistant drafts orders but a human approves them, plain English to a tested strategy, retrieval over the research notes, and a trade-review agent checked against a human rater. Then one sentence on scope limits: other instruments, fine-tuning, autonomous trading and live funded accounts are out.]

# AI Solutions

<!--
SOURCES: docs/PRD.md section 4; docs/report/sources.md (`make report-sources`).
TARGET: about 1,200 words. Name the course module (M1 to M6) each feature
demonstrates. Diagram and screenshots go in the Appendix.
-->

## Two models and LLM foundations

<!-- SOURCES: Report: sections in src/ilqs/llm/*.py; docs/DECISIONS.md. TARGET: about 200 words. M1. -->

[TO WRITE: we call Claude through its command-line tool and Gemini through Google's API, behind one shared interface so every experiment runs on both. Why two model families with different training cutoffs. Every call is cached by a fingerprint of the request, so a rerun costs nothing and gives the same answer. Tokens, latency and whether the answer parsed are logged for every call. Temperature can only be changed for Gemini.]

## Prompt engineering and structured output

<!-- SOURCES: Report: sections in src/ilqs/llm/prompts.py, checks.py, src/ilqs/agents/prompts.py, src/ilqs/core/models.py (MarketCall). TARGET: about 250 words. M2. Cite Wei et al. (2022). -->

[TO WRITE: the prompt strategies we compared (zero-shot, few-shot, role and chain-of-thought) and the three ways we show the same data (table, prose, indicator summary). Every answer must be JSON in one fixed shape: direction, confidence, horizon, a one-sentence reason and key levels. A check flags any reason that quotes a price not in the window, which catches made-up numbers.]

## Retrieval over the research notes

<!-- SOURCES: Report: sections in src/ilqs/rag/*.py. TARGET: about 200 words. M3. Cite Lewis et al. (2020), Robertson and Zaragoza (2009), Cormack et al. (2009). -->

[TO WRITE: how the notes are split into chunks, how we search them two ways (meaning-based embeddings and keyword BM25) and merge the two rankings, the optional re-ranking step, and the rule that every answer must cite the chunks it used.]

## Fine-tuning versus retrieval

<!-- SOURCES: docs/PLAN.md; docs/STYLE.md scope list. TARGET: about 150 words. M4. Cite Hu et al. (2021), Rafailov et al. (2023). -->

[TO WRITE: say plainly that we chose not to fine-tune, and why retrieval fits better: the corpus is small and changes, answers need citations, we have no preference data, and training on price history would make contamination worse. Then one or two sentences on the small calibration model we do train on top of the LLM's confidence.]

## Agents and tools

<!-- SOURCES: Report: sections in src/ilqs/agents/*.py, src/ilqs/tools/*.py, src/ilqs/labels/rubric.py, src/ilqs/eval/agreement.py. TARGET: about 250 words. M5. Cite Yao et al. (2023). -->

[TO WRITE: the assistant can call tools (get bars, run a backtest, draft an order and others) with a limit on calls per turn. A second agent, the risk critic, reviews each drafted order and can only make it smaller or cancel it. The trade-review agent writes a review of each closed trade and remembers its lessons. An LLM judge scores those reviews with the same five-part rubric Osamah used by hand, so we can measure how often the judge agrees with a person. The same tools are also offered through MCP.]

## Guardrail and human oversight

<!-- SOURCES: Report: sections in src/ilqs/guardrail/*.py, src/ilqs/broker/account_guard.py, order_manager.py; docs/STYLE.md. TARGET: about 150 words. M6. -->

[TO WRITE: the model is "on the loop, not in the loop". It may only draft limit orders with a stop and a target attached. Fixed rules written in code (not in a prompt) check every order: size, daily loss room, time to the forced flat, distance from the last price. Nothing is sent without a human click, or a human-enabled auto-approve rule with strict limits. Live funded accounts are refused in code.]

# Results

<!--
SOURCES: results/<name>.json and results/<name>.md for the full run,
results/agreement.json, results/labels_summary.json; Report: sections in
src/ilqs/eval/*.py and src/ilqs/llm/calibration.py.
TARGET: about 900 words plus the last two subsections. Keep every n and interval.
-->

## Net skill after costs

<!-- SOURCES: results/<name>.json, panel net_skill. Cite Wilson (1927). -->

On n = [[n]] windows, [[model]] called the direction correctly [[hit rate]]% of the time (95% Wilson interval [[low]] to [[high]]), against [[coin]]% for a paired coin on the same windows. After 2.77 ticks per round turn, the mean result was [[ticks]] ticks per call. The one-sided binomial p-value was [[p]] (Holm-adjusted [[p_holm]]). [TO WRITE: one or two sentences on what this means for a trader deciding whether to act on the calls.]

## Calibration

<!-- SOURCES: results/<name>.json, panel calibration. Cite Guo et al. (2017), Brier (1950). -->

Across [[n]] calls, the Brier score was [[brier]] and the expected calibration error was [[ece]]. When [[model]] said it was [[stated]]% confident, it was right [[actual]]% of the time, an overconfidence gap of [[gap]] points. [TO WRITE: whether the calibrated percentage shown in the app fixes this, in plain words.]

## Self-consistency

<!-- SOURCES: results/<name>.json, panel self_consistency. Cite Wang et al. (2023). -->

Over [[n windows]] windows with [[n samples]] samples each, [[model]] agreed with its own majority answer [[agreement]]% of the time, with a mean answer entropy of [[entropy]] bits. [TO WRITE: what it says about reading versus guessing when a model disagrees with itself on the same chart.]

## Framing

<!-- SOURCES: results/<name>.json, panel framing. Cite McNemar (1947). -->

Showing the same [[n]] windows as a table, as prose and as an indicator summary changed the called direction in [[flip rate]]% of pairs. McNemar's exact test gave p = [[p]] for [[framing A]] versus [[framing B]]. [TO WRITE: why a model that really reads the market should not care how the same data is shown.]

## Contamination

<!-- SOURCES: results/<name>.json, panel contamination; Report: section in src/ilqs/eval/probe.py. -->

Before its cutoff, [[model]] was right [[pre]]% of the time (n = [[n pre]]); after it, [[post]]% (n = [[n post]]). For the masked-window probe, it guessed the correct year [[probe]]% of the time against a chance rate of [[chance]]%. [TO WRITE: compare Claude and Gemini on the same 2025 windows, which are before one model's cutoff and after the other's, and say what the difference suggests.]

## Baselines and the volatility side test

<!-- SOURCES: results/<name>.json, panels gbm_baseline, volatility, strategy_comparison. -->

The gradient-boosted baseline on the same backward features reached an out-of-sample AUC of [[auc]] (n = [[n]]). For next-hour volatility, [[model]] scored [[llm vol]] against [[baseline vol]] for the baseline. [TO WRITE: the point that direction is hard for any model, while volatility is partly predictable.]

## Retrieval

<!-- SOURCES: retrieval result file (run `ls results/`); labels/rag_questions.csv (Osamah). -->

On [[n]] hand-labeled questions, recall at 5 was [[dense]] for dense retrieval, [[hybrid]] for hybrid and [[rerank]] for hybrid with re-ranking. Mean reciprocal rank was [[mrr best]] for the best setting. [TO WRITE: which setting the app uses and why.]

## Agents and judge agreement

<!-- SOURCES: results/agreement.json, results/labels_summary.json; labels/review_scores.csv (Osamah). Cite Cohen (1968). -->

Across [[n turns]] assistant turns, [[tool success]]% of tool calls succeeded, with a median of [[steps]] steps and [[latency]] seconds per turn. On [[n reviews]] trade reviews scored by both the human rater and the LLM judge with the same rubric, weighted Cohen's kappa for the overall score was [[kappa]] (95% interval [[low]] to [[high]]). [TO WRITE: on which of the five rubric parts the judge and the human disagreed most, and a guess at why.]

## Multiple testing

<!-- SOURCES: results/<name>.json, field p_holm of each headline panel. Cite Holm (1979). -->

After Holm correction across the five headline tests, [[k]] of 5 remained significant at the 0.05 level. [TO WRITE: one sentence on what survives the correction.]

## Revisiting midterm expectations

<!-- SOURCES: the midterm deck; the results above. TARGET: about 250 words; end each with confirmed, refuted or mixed. -->

**Contamination.** Midterm expectation: better accuracy before the cutoff (memory, not prediction). Found: [[finding]]. Verdict: [[confirmed, refuted or mixed]]. The midterm's cutoff assumption was itself wrong for current models (see Data), so this test changed shape.

**Self-consistency.** Midterm expectation: the answer flips often. Found: [[finding]]. Verdict: [[confirmed, refuted or mixed]].

**Framing.** Midterm expectation: the call changes with the format, not the market. Found: [[finding]]. Verdict: [[confirmed, refuted or mixed]].

**Calibration.** Midterm expectation: overconfident; "70%" lands near 50%. Found: [[finding]]. Verdict: [[confirmed, refuted or mixed]].

**Net skill.** Midterm expectation: no better than the coin after 2.77 ticks. Found: [[finding]]. Verdict: [[confirmed, refuted or mixed]].

## Limitations and ethics

<!-- SOURCES: docs/STYLE.md; docs/PRD.md section 2; docs/DECISIONS.md (simulated intrabar fills). TARGET: about 350 words. M6. -->

[TO WRITE: two or three short paragraphs. Limitations: one instrument and one period; fills inside a bar are simulated; sample sizes limited by free-tier rate limits; one human rater; model versions change. Ethics: what data each provider received and why trades went to Claude only; the risk of presenting model calls as advice; how human oversight is built into the order flow; and a clear statement that nothing here is investment advice.]

# Team Member Contributions

<!-- SOURCES: the team. TARGET: about 150 words. Each member fixes their own sentence if wrong and replies "approved" in the group chat. When all four have approved, delete the [TO APPROVE] marker. -->

Jay Barrett designed and built the system: the data pipeline, simulator and backtester, the desk app, the evaluation code, retrieval, the agents and the guardrail. Camden Barner integrated Gemini as the second model, confirmed its model id and training cutoff, and ran the Gemini evaluations. Sruti Bandlamuri wrote and assembled this report, including the acknowledgement of AI use. Osamah Ba Hamid produced the human ratings of the trade reviews and wrote the research questions used to measure retrieval. [TO APPROVE: each member confirms this statement.]

\newpage

# Appendix {-}

<!-- Outside the 6-page body. AI_ACKNOWLEDGEMENTS.md and references.md are appended by `make report`. -->

## A. Screenshots and figures {-}

<!-- Images go in docs/report/figures/ as ![Caption.](figures/<name>.png){width=90%}. Planned: Desk with a drafted ticket; replay with stop and target boxes; Monte Carlo summary; Results tab; Labels tab; an architecture diagram. -->

[TO WRITE: add the screenshots listed in the comment above, each with a one-line caption that says what the reader is looking at.]

## B. Result tables {-}

<!-- SOURCES: results/<name>.md has ready-made tables for each test; copy them here. -->

[TO WRITE: one table per headline test, each with its n and intervals, copied from results/<name>.md.]
