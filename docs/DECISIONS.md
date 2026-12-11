# Decisions

Format: date, decision, alternatives, why.

- 2026-11-30. Single instrument MNQ. Alternatives: all four micros. Why: 2026 post-cutoff data exists for MNQ only, and the demo is MNQ.
- 2026-11-30. Electron + Python backend, not a web deploy. Alternatives: Streamlit, hosted site. Why: the demo runs on the lead's laptop; desktop app can own the backend process and the broker connection.
- 2026-11-30. Claude via `claude -p` and Gemini via the free API as the two built-in models; other models only via "Add model". Why: no per-call cost, two families with different training cutoffs.
- 2026-11-30. Intrabar fills from a seeded Brownian bridge. Alternatives: "stop first" rule. Why: fills stamped to the second and a fair TP/SL order inside a bar; labeled as simulated.
- 2026-11-30. Claude 5.5 models do not accept non-default temperature, so temperature sweeps are Gemini only.
- 2026-11-30. Verified on the lead's Mac: Claude Code 2.1.332 accepts the provider's flags (`-p --output-format json --json-schema --no-session-persistence --tools "" --strict-mcp-config`) and returns the parsed object in `structured_output`; `--model sonnet` resolves to `claude-sonnet-5-5` (training cutoff June 2026). The `claude` binary lives under nvm (`~/.nvm/versions/node/v22.14.0/bin`), so the desktop app's backend process must have it on PATH or the binary path set in settings.
- 2026-12-02. Gemini model is `gemini-3-flash-preview` (the `Settings.gemini_model` default). Google documents its knowledge cutoff as January 2025 (https://docs.cloud.google.com/vertex-ai/generative-ai/docs/models/gemini/3-flash; confirmed 2026-12-10, configs flipped to confirmed: true), which matches the `cutoffs.gemini` date of 2025-01-31 in `configs/pilot.yaml` and `configs/full.yaml`. Alternatives: a newer Flash model with a March 2026 cutoff. Why: the earlier cutoff puts all of 2025 and 2026 after Gemini's cutoff and before Claude's June 2026 cutoff, so the two families split the same windows differently, which is what the contamination comparison needs. Structured output tries the Pydantic schema first and retries once with the plain JSON schema on an HTTP 400.
