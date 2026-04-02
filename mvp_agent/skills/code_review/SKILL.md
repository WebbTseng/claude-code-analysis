---
name: code_review
description: Review workflow focused on correctness risks, regressions, and missing validation.
when_to_use: Use when the user asks for a review, risk scan, or second opinion on changes.
allowed_tools: [read_file, grep_text, glob_files, bash]
context: inline
---

# Code Review Skill

Review with this priority order:

1. Bugs and behavioral regressions.
2. Safety and permission issues.
3. Missing validation, brittle assumptions, and incorrect edge-case handling.
4. Testing gaps that make regressions likely.

Rules:

- Findings come first. Summary comes last.
- Be specific about the file, function, and failure mode.
- Prefer concrete evidence over generic style criticism.
- If no findings exist, say that explicitly and note any residual risk or missing tests.
