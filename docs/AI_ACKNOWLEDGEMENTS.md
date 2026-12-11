## C. Use of AI tools {-}

<!--
SOURCES: this file is the single source for the AI-use statement. `make report`
appends it to report.md as an appendix section. Citations are APA 7 and match
references.md. Each member fills in their own line in the last part; write
"None" if you used no AI tool. Delete each [TO WRITE] marker once done.
-->

The course syllabus requires that any use of generative AI be acknowledged or cited. This section lists every AI tool we used, what we used it for, and how its output was checked. Citations follow APA style; full entries are in the references.

**AI used to build the project.**

- Claude Code (Anthropic, 2026c), running Claude Opus 5.5 (Anthropic, 2026b), directed by Jay Barrett. Used to plan the system, to write most of the Python and TypeScript code and its tests, to review code written by other agents and teammates, to write the repository documentation, and to draft this report's outline and first drafts of the Business Problem and Data sections.

**AI as the subject of the research.**

- Claude (Anthropic, 2026b), called through the Claude Code command-line interface, and Gemini (Google, 2026a), called through the Gemini Developer API, are the two models whose market calls we evaluate. Claude also runs the in-app assistant, the risk critic, the trade-review agent and the LLM judge. These models are research subjects and parts of the system, not authors of this report. Their outputs are data, and the Results section reports them as data.

**How AI output was checked.** Team members read, tested and edited all AI-generated code, text and plans before use. Code had to pass the project's automated tests and a separate test audit. Every number in this report is computed by our code from the evaluation files; no reported number was produced by an AI model. The human labels were made by a team member without AI help, so they are an independent reference for the LLM judge. The team takes full responsibility for the content of this report.

**Privacy.** Only market data windows were sent to Gemini, because Google may use free-tier inputs to improve its products (Google, 2026b). Anonymized trade records were sent only to Claude.

**Filled in by each team member.** Each member lists any AI tool they used for this project that is not covered above: the tool and version, what it was used for, and how the output was checked. Use the same style, for example: "Grammarly (Grammarly, 2026) was used to check spelling in the Results section; every suggestion was reviewed by hand." Add a reference entry for any new tool to references.md.

- Jay Barrett: covered above. [TO WRITE: add any other tool, or delete this marker.]
- Camden Barner: [TO WRITE: AI tools used while building the Gemini provider, or "None".]
- Sruti Bandlamuri: [TO WRITE: AI tools used while writing and editing the report, or "None".]
- Osamah Ba Hamid: [TO WRITE: confirm the labels were made without AI help, and list any other AI use, or "None".]
