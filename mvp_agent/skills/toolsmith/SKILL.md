---
name: toolsmith
description: Focused workflow for changing the Python tool runtime and file-based tool implementations.
when_to_use: Use when the task touches files under src/mvp_agent/tools or needs changes to tool execution behavior.
allowed_tools: [read_file, grep_text, glob_files, edit_file, apply_patch, bash]
context: inline
paths: [src/mvp_agent/tools/**]
---

# Toolsmith Skill

Use this workflow when changing tool implementations:

1. Inspect the current tool contract and surrounding runtime before editing.
2. Preserve tool metadata quality so downstream orchestration and transcript logic stay intact.
3. Prefer narrow edits that keep read-only and mutating behaviors explicit.
4. If a tool change affects prompting, orchestration, or permissions, call that out directly.

Rules:

- Do not broaden a tool's blast radius without saying why.
- Keep tool inputs and outputs structured enough for later automation and evals.
- When changing file tools, verify the path handling and error mode.
