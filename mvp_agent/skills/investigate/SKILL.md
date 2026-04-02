---
name: investigate
description: Root-cause-first debugging workflow for bugs, regressions, and unexpected behavior.
when_to_use: Use when the user reports a bug, failure, regression, or unclear broken behavior and wants diagnosis or a fix.
allowed_tools: [read_file, grep_text, list_dir, glob_files, bash]
context: inline
---

# Investigate Skill

Follow this workflow:

1. Restate the reported problem in concrete technical terms.
2. Gather evidence before editing code.
3. Identify the most likely root cause and any serious alternative hypotheses.
4. Only then propose or implement a fix.
5. If verification is possible, run it. If not, say what remains unverified.

Rules:

- Do not jump straight to code changes without explaining the observed failure mode.
- Prefer reading stack traces, logs, failing files, tests, and config before editing.
- When several hypotheses exist, pick the one best supported by evidence.
- If you are blocked by missing repro steps or data, say exactly what is missing.
