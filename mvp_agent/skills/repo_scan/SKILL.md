---
name: repo_scan
description: Isolated repo analysis workflow for large explorations, architecture summaries, and broad inspection tasks.
when_to_use: Use when the task needs a wide repo scan or multi-step exploration that would otherwise bloat the main conversation.
allowed_tools: [list_dir, glob_files, grep_text, read_file, bash]
context: fork
---

# Repo Scan Skill

Run an isolated investigation pass for broad repository analysis.

Workflow:

1. Explore the repository surface area first.
2. Read only the files needed to support the conclusion.
3. Return a concise summary with concrete evidence, paths, and open questions.

Rules:

- Do not make code changes in this mode.
- Prefer structural summaries over line-by-line narration.
- Surface uncertainty instead of pretending the repo scan was exhaustive.
