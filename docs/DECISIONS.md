# Decisions

Format: date, decision, alternatives, why.

- 2026-11-30. Single instrument MNQ. Alternatives: all four micros. Why: 2026 post-cutoff data exists for MNQ only, and the demo is MNQ.
- 2026-11-30. Electron + Python backend, not a web deploy. Alternatives: Streamlit, hosted site. Why: the demo runs on the lead's laptop; desktop app can own the backend process and the broker connection.
- 2026-11-30. Claude via `claude -p` and Gemini via the free API as the two built-in models; other models only via "Add model". Why: no per-call cost, two families with different training cutoffs.
- 2026-11-30. Intrabar fills from a seeded Brownian bridge. Alternatives: "stop first" rule. Why: fills stamped to the second and a fair TP/SL order inside a bar; labeled as simulated.
- 2026-11-30. Claude 5.5 models do not accept non-default temperature, so temperature sweeps are Gemini only.
