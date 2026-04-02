# MVP Agent

Minimal Python CLI coding agent MVP.

## Quick start

```bash
cd mvp_agent
python -m venv .venv
source .venv/bin/activate
pip install -e .
mvp-agent "read README.md"
mvp-agent repl
```

## Current backends

- `mock`: rule-based backend for validating the agent loop and tool execution
- `openai`: real OpenAI chat completions backend with tool calling

## Supported tools

- `read_file`
- `write_file`
- `edit_file`
- `apply_patch`
- `list_dir`
- `glob_files`
- `grep_text`
- `use_skill`
- `bash`

## OpenAI usage

```bash
cd mvp_agent
python -m venv .venv
source .venv/bin/activate
pip install -e .
export OPENAI_API_KEY=your_key
mvp-agent --model-backend openai --model gpt-4.1-mini "read README.md and summarize it"
```

## Resume a session

```bash
mvp-agent resume <session_id>
mvp-agent resume <session_id> "continue from where we left off"
```

## Skills

Bundled skills live under [skills](/Users/chiweitseng/Documents/playwight_test/claude_code/claude-code-analysis/mvp_agent/skills), and project skills can be added as `.claude/skills/<name>/SKILL.md`.

```bash
mvp-agent skills
mvp-agent --skill investigate "debug why the test is failing"
mvp-agent "use /code_review to review these changes"
```

## Run reasoning evals

```bash
cd mvp_agent
source .venv/bin/activate
mvp-agent-eval
```

OpenAI-backed evals are also supported:

```bash
export OPENAI_API_KEY=your_key
mvp-agent-eval --model-backend openai --model gpt-4.1-mini
```
