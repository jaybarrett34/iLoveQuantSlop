# Build plan: Can an LLM Read the Market?

MIS 556 (Generative AI for Business), Group 8. Written 2026-11-29 from a full read of the D2L course content (Modules 0 to 6, syllabus, hands-on demo index, project docs) and the local data.

## 1. What is actually required

Source: D2L "Team Project", "Mid-term Milestone", "Presentation and Final Report".

- Real business problem, real data, AI methods. Python suggested. "Sophisticated methods, insightful results and meaningful interpretation."
- Presentation: 10 to 15 minutes, PPT plus optional in-software demo, every member presents a part. Group 8 presents Thu Dec 3. Show what is done plus what will be done by Dec 11.
- Report: one PDF, minimum 6 pages body, 12 pt, single spaced, 1 inch margins. Sections: business problem, data, project goals, AI solutions, results, team contribution statement all members agree on. Extra screenshots and references go in an appendix.
- Grading: 50% presentation, 50% report. The app itself is not graded.
- "Do NOT change your project last minute." Keep the midterm question and its four tests.
- Syllabus: graduate students are expected to "develop customized AI solutions". GenAI use is allowed and expected but must be acknowledged or cited (MLA or APA). The report needs an AI-use statement.

## 2. What the course covered, and where each piece lands in the build

- M1 Foundations: tokens, context window, temperature, training cutoff, open vs closed models. Lands in: the contamination test (cutoffs), the two-model comparison (Gemini vs Claude), token and latency logging.
- M2 Prompt engineering: delimiters, zero-shot, few-shot, role, chain-of-thought, meta prompting (self-critique), condition checks, structured JSON output, temperature, API vs chat interface, privacy of API calls (training vs retention vs disclosure). Lands in: the prompt strategy library, the JSON schema, the framing test, and a privacy note on what each provider receives.
- M3 RAG: phase 1 (ingestion, chunking: fixed, recursive, semantic; sentence-transformer embeddings; vector DB), phase 2 (query embedding, top-K cosine, augmentation, cited sources), advanced (query transformation, cross-encoder re-ranking, hybrid dense plus keyword, multi-hop, Self-RAG). Lands in: the research-notes RAG over trade-tape's 106 notes, with a small retrieval ablation.
- M4 Fine-tuning: SFT/instruction tuning, preference tuning, RFT, RAG vs fine-tuning tradeoff table, evaluation before vs after. Course demos used OpenAI fine-tuning, Qwen, and AWS Bedrock. Lands in: a written RAG-vs-fine-tuning decision. A Qwen LoRA run is a stretch goal only.
- M5 Agents: workflow vs autonomous agent, ReAct (Thought, Action, Observation), CoT, short and long-term memory, multi-agent sequential and parallel, tool use and function calling with JSON, MCP, skills, LangGraph. Lands in: a trade-review agent with JSON tools and lesson memory, plus a sequential analyst then risk-critic chain that ends at a deterministic guardrail.
- M6 Risk and ethics: bias, misinformation, privacy, accountability, human oversight. Lands in: the "on the loop, not in the loop" design, the anonymized trade data, the hallucination check, and the limitations section.

## 3. Data on hand (verified 2026-11-29)

- Databento CME Globex 1-minute OHLCV, MNQ/MES/MYM/M2K, 2021-01-03 to 2025-12-31, about 1.7M bars each. Location: `~/Projects/topstep/data_upload/*_history*.csv.gz` (columns t,o,h,l,c,v,instrument_id; naive UTC; raw contracts, roll by volume). Licensed: never committed.
- 2026 MNQ only, from ProjectX: about 68k 1-minute bars, 2026-08-03 to 2026-10-09 (`topstep/data/mnq_2026_raw.json`). The sealed holdout file (2026-06-29 to 08-28) was already opened once and is marked spent; it can still serve as post-cutoff data for an LLM test, since its seal was about strategy search, not LLM evaluation.
- 1,072 fills (the 536 round trips) in `topstep/data/all_fills.json`. Contains account IDs: anonymize before use, never commit, never send raw to a provider.
- trade-tape (MIT, ours): 106 research notes (RAG corpus), `bin/edge/ml_ceiling.py` (gradient-boosted baseline), `bin/edge/ml_risk.py` (volatility side model), `research/10` (the original four-experiment design), `research/107` (coin-paired scoring at 2.77 ticks).

## 4. The midterm framing has to be corrected on one point

The midterm said "2025 to 2026 is held out and after the models' cutoffs". That is no longer true for current models.

- Claude Sonnet/Opus/Haiku 5.5: training cutoff June 2026 (Anthropic models overview). Everything in the Databento set is pre-cutoff. Only the Jul to Oct 2026 MNQ bars are post-cutoff.
- Gemini 3 family: knowledge cutoff January 2025 per Google's model page as of late 2025. Must re-verify the exact free-tier model ID and cutoff at build time with `models.list`.

This makes the contamination test better, not worse: 2025 is post-cutoff for Gemini and pre-cutoff for Claude. Same windows, same prompts, opposite contamination status. That is a clean difference-in-differences.

## 5. Model access

- Gemini via a free API key. Rate limited. Free-tier inputs may be used by Google to improve products (Gemini pricing page), so only market windows go to Gemini, never trade logs.
- Claude via `claude -p` (headless Claude Code on the plan). No per-call cost. Rate limited per usage window, slower per call, and Claude 5.5 does not accept non-default temperature. Self-consistency therefore runs at default temperature for Claude, and temperature sweeps are Gemini only.
- Every response is cached on disk keyed by sha256(model, prompt, params). Reruns and the demo cost nothing and work offline.

## 6. What to build (minimum, in order)

All Python, one package, small classes with one job each.

1. `data/`: `BarStore` loads csv.gz into Parquet once, builds a continuous front-month series per root, and serves windows. `WindowSampler` draws a stratified sample (instrument x year x time of day x volatility tercile). `Features` computes backward-only features. Test: no bar after the window end ever enters a prompt.
2. `llm/`: `LLMProvider` interface with `GeminiProvider` and `ClaudeCLIProvider`. `ResponseCache`. `RateLimiter`. Pydantic `MarketCall {direction: up|down|flat, confidence: 0..1, horizon_minutes, rationale, key_levels}`. Invalid JSON gets one retry, then is logged as a failure, not silently dropped.
3. `prompts/`: strategies (zero-shot, few-shot, CoT, role) x framings (raw table, narrative, indicator summary), all with delimiters and an explicit schema.
4. `eval/`: the five tests plus baselines, all computed in code, never by the LLM.
   - Net skill: hit rate and P&L after 2.77 ticks vs a paired coin, Wilson CI, binomial test.
   - Calibration: reliability diagram, Brier score, ECE.
   - Self-consistency: agreement rate and answer entropy over N samples.
   - Framing: flip rate, McNemar test between framings.
   - Contamination: pre vs post cutoff accuracy per model, plus a masked-window probe (dates removed, prices rescaled, ask for the date or instrument).
   - Baselines: coin, and the gradient-boosted model from trade-tape (reproduce AUC near 0.50 out of sample). Holm correction across tests.
5. `rag/`: chunk the research notes (fixed vs recursive), sentence-transformers embeddings, FAISS, BM25, reciprocal rank fusion, cross-encoder re-rank, cited answers. A 20-question hand-labeled set gives recall@k and MRR for dense vs hybrid vs hybrid plus re-rank.
6. `agents/`: a trade-review agent (ReAct with JSON tools: get_trade, get_bars_around, compute_stats, search_notes, save_lesson). It writes a structured review and stores lessons in SQLite plus a vector index. Plus a sequential desk: analyst call, then a risk-critic agent, then a deterministic guardrail that can block, then the human. Uses Claude only, on anonymized trades.
7. `app/`: one Streamlit app with four tabs: Analyst (live or cached call with framing/strategy pickers), Research desk (RAG chat with citations), Trade review (agent trace), Results (charts from the eval artifacts). Offline mode reads only the cache.

Out of scope: React frontend, order engine, WebSocket replay, deployment, strict-mypy CI theater, DPO, a bull-vs-bear debate. Fine-tuning becomes the M4 tradeoff discussion, with an optional Qwen LoRA only if everything else is done.

## 7. Sample size and call budget (estimates, to confirm with a pilot)

- Main sample: about 300 windows across instruments and years, 3 framings, 1 strategy at first. About 900 calls per model.
- Strategy comparison: 100 windows x 4 strategies on the table framing. About 400 calls per model.
- Self-consistency: 20 windows x 20 samples. About 400 calls per model.
- Contamination post-cutoff arm for Claude: about 150 windows from Aug to Oct 2026 MNQ.
- Total: roughly 2,000 to 2,500 calls per model. The pilot (20 windows) measures real latency and rate limits before committing. Cut sizes if the pilot says so and report the actual n.

## 8. Schedule

- Mon Nov 30: data layer, providers, cache, prompts, pilot.
- Tue Dec 1: main eval runs (cached), RAG index, Streamlit shell.
- Wed Dec 2: charts, slides drafted from real numbers, dry run. Demo works offline.
- Thu Dec 3: present. Results so far plus what remains.
- Dec 4 to Dec 10: finish the runs, agent evaluation, report writing, PPT update.
- Dec 11: submit PDF and final PPT.

## 9. Presentation split (four members, about 3 minutes each)

1. Problem and data.
2. AI solution: prompting, two models, RAG, agent, guardrail, mapped to modules.
3. Live demo.
4. Results, business takeaways, ethics, what lands by Dec 11.

## 10. Open items

- Team assignments for build tasks and speaking parts.
- Confirm the Gemini free-tier model ID and its cutoff at build time.
- Confirm whether the midterm deck promised anything beyond the four tests.
