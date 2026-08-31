# PRACT-120

**Product Reliability Assessment of Chat Tools** is a reproducible synthetic benchmark for complete AI chat products and agentic interfaces, not isolated foundation models.

It contains 120 complex tasks across web research, closed-corpus RAG, Word, Excel and cross-application work. The release includes exact prompts, all input files, a 120-document synthetic corpus, task-level gold keys, corpus ground truth, run protocols, scoring rules, agent instructions and validators. Prior product runs and scores are deliberately excluded.

The full release is split into:

- `01_RUNNER`, which is safe to give to the tested system;
- `02_EVALUATOR`, which must remain hidden until the raw result is frozen.

PRACT-120 reports both the primary product score including real and proven zeros, and a diagnostic mean among non-zero answers. True N/A cases are excluded only when an external test-side reason is demonstrated.

The package can be opened directly as a project in Codex, Claude Code, Cursor or another file-aware agent environment.

Copyright: Maracuya AI (https://maracuya.ru). License: CC BY 4.0. Required attribution: PRACT-120, Maracuya AI, https://maracuya.ru.

