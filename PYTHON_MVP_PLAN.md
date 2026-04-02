# Python CLI Agent MVP Blueprint

## Goal

Build a runnable Python CLI agent MVP inspired by Claude Code's core loop, while explicitly removing product/platform systems that are not required for a first working version.

The MVP target is:

- run from CLI
- send user input to an LLM
- allow the model to call a small tool set
- execute tools safely with a minimal permission layer
- feed tool results back into the loop
- stop when the model returns a final answer

This is not a full Claude Code clone.
This is a minimal agent runtime.

## Product Boundary

### In scope

- CLI entrypoint
- interactive REPL and one-shot mode
- chat transcript in memory and optional local persistence
- tool calling loop
- minimal tool registry
- minimal permission prompts
- small built-in tools:
  - `bash`
  - `read_file`
  - `write_file`
- configurable model backend

### Out of scope for MVP

- telemetry
- analytics
- GrowthBook / feature flags
- remote control / bridge
- MCP
- plugin system
- TUI / React / Ink UI
- voice
- OAuth flows
- IDE integration
- multi-agent / swarm
- background sessions / daemon
- scheduled tasks / cron
- advanced memory systems
- prompt compaction
- enterprise policy systems

## Priority Model

### P0: required for MVP

1. CLI bootstrap
2. model client
3. message schema
4. agent loop
5. tool abstraction
6. tool registry
7. bash/read/write tools
8. permission checks
9. transcript persistence

### P1: add after MVP works

1. edit tool with diff support
2. session resume
3. better prompt templates
4. max-turn and token controls
5. richer permission rules
6. basic plan/todo file support

### P2: keep removed until there is pressure

1. MCP
2. plugins
3. remote execution
4. background jobs
5. telemetry
6. multi-agent
7. advanced memory extraction
8. UI-heavy features

## Suggested Directory Structure

```text
mvp_agent/
├── pyproject.toml
├── README.md
├── src/
│   └── mvp_agent/
│       ├── cli.py
│       ├── config.py
│       ├── types.py
│       ├── agent/
│       │   ├── loop.py
│       │   ├── model.py
│       │   ├── prompts.py
│       │   ├── session.py
│       │   └── transcript.py
│       ├── tools/
│       │   ├── base.py
│       │   ├── registry.py
│       │   ├── bash.py
│       │   ├── read_file.py
│       │   └── write_file.py
│       ├── safety/
│       │   ├── permissions.py
│       │   └── sandbox.py
│       └── storage/
│           └── paths.py
└── tests/
    ├── test_loop.py
    ├── test_permissions.py
    └── test_tools.py
```

## Core Runtime Design

### 1. CLI layer

File: `cli.py`

Responsibilities:

- parse command line args
- support:
  - `agent "prompt"`
  - `agent repl`
  - `agent resume <session_id>`
- construct config
- create tool registry
- create agent session
- hand off to agent loop

Suggested commands:

```bash
agent "summarize this repo"
agent repl
agent repl --model gpt-4.1
agent "find TODOs in src and report them" --cwd .
```

### 2. Agent loop

File: `agent/loop.py`

This is the system center.

Core algorithm:

```python
while turn_count < max_turns:
    response = model_client.complete(messages, tools=tool_schemas)

    if response.final_text and not response.tool_calls:
        append assistant message
        return final result

    append assistant message

    for tool_call in response.tool_calls:
        check permission
        run tool
        append tool_result message
```

Responsibilities:

- maintain message list
- call model with tool schemas
- parse tool calls
- dispatch tool execution
- append tool results back to transcript
- stop safely on final answer, error, or max turns

### 3. Model client

File: `agent/model.py`

Use one provider first.

Recommendation:

- start with OpenAI Responses API or Chat Completions with tool calling
- alternatively Anthropic if that is your target

The client should hide provider-specific details behind one interface:

```python
class ModelClient(Protocol):
    def complete(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        system_prompt: str,
    ) -> ModelResponse: ...
```

`ModelResponse` should contain:

- `assistant_text`
- `tool_calls`
- `raw`
- `usage`

### 4. Message schema

File: `types.py`

Keep message types small and explicit.

Suggested types:

```python
@dataclass
class Message:
    role: Literal["system", "user", "assistant", "tool"]
    content: str
    tool_call_id: str | None = None
    tool_name: str | None = None
```

Also define:

- `ToolCall`
- `ToolResult`
- `ModelResponse`
- `SessionState`

### 5. Tool abstraction

File: `tools/base.py`

Do not copy the full Claude Code tool protocol.
Keep only what the MVP needs.

Suggested interface:

```python
class Tool(Protocol):
    name: str
    description: str
    input_schema: dict

    def is_read_only(self, args: dict) -> bool: ...
    def requires_confirmation(self, args: dict) -> bool: ...
    def run(self, args: dict, context: ToolContext) -> ToolResult: ...
```

`ToolContext` should include:

- cwd
- session_id
- config
- transcript path

### 6. Tool registry

File: `tools/registry.py`

Responsibilities:

- register built-in tools
- expose tool schemas to model
- resolve tool by name

Suggested shape:

```python
class ToolRegistry:
    def __init__(self, tools: list[Tool]):
        self._tools = {tool.name: tool for tool in tools}

    def get(self, name: str) -> Tool: ...
    def specs(self) -> list[dict]: ...
```

### 7. Permission layer

File: `safety/permissions.py`

This should be minimal.
Do not replicate Claude Code's full rule engine yet.

Permission modes:

- `allow_all`
- `ask_on_write`
- `ask_on_dangerous`
- `read_only`

Rules:

- `read_file`: allow
- `bash`: ask by default
- `write_file`: ask by default
- if command matches dangerous prefixes, force ask or deny

Suggested dangerous patterns:

- `rm -rf`
- `sudo`
- `git push`
- `git reset --hard`
- `chmod -R`
- `curl ... | sh`

Suggested API:

```python
class PermissionManager:
    def check_tool_call(self, tool_name: str, args: dict) -> PermissionDecision: ...
```

### 8. Tools to implement first

#### `read_file`

Use for:

- opening source files
- reading configs
- grounding the model

Input:

- `path`

Output:

- text content
- optionally truncated with a clear marker

#### `write_file`

Use for:

- creating or replacing simple files

Input:

- `path`
- `content`

Output:

- success message

MVP note:

- do full overwrite only
- do not implement patching in v1

#### `bash`

Use for:

- repo inspection
- running tests
- listing files

Input:

- `command`
- optional `timeout`

Output:

- stdout
- stderr
- exit code

MVP note:

- set timeout
- set output cap
- run in chosen cwd

### 9. Transcript persistence

Files:

- `agent/transcript.py`
- `agent/session.py`

Keep this simple:

- each session has an ID
- save transcript to `~/.mvp-agent/sessions/<id>.jsonl`
- each message written as one JSON object per line

Benefits:

- debugging
- replay
- future resume support

### 10. Prompt design

File: `agent/prompts.py`

Need only one system prompt initially.

System prompt should say:

- you are a CLI coding agent
- use tools when needed
- prefer reading before writing
- do not assume file contents
- explain actions briefly
- stop when the user request is satisfied

Keep this short.
Do not import the full Claude Code prompt stack.

## MVP Execution Flow

```text
CLI input
  -> create session
  -> load system prompt
  -> load tools
  -> send messages + tool schemas to model
  -> if tool call:
       permission check
       run tool
       append tool result
       continue
  -> else:
       print final answer
       save transcript
```

## Minimal Pseudocode

```python
def run_agent(user_input: str, config: Config) -> str:
    session = SessionState.new(config=config)
    tools = ToolRegistry([BashTool(), ReadFileTool(), WriteFileTool()])
    permissions = PermissionManager(config.permission_mode)

    messages = [
        Message(role="system", content=build_system_prompt()),
        Message(role="user", content=user_input),
    ]

    for _ in range(config.max_turns):
        response = model.complete(messages, tools=tools.specs(), system_prompt="")

        if response.assistant_text:
            messages.append(Message(role="assistant", content=response.assistant_text))

        if not response.tool_calls:
            return response.assistant_text

        for call in response.tool_calls:
            decision = permissions.check_tool_call(call.name, call.arguments)
            if decision.behavior == "deny":
                messages.append(
                    Message(
                        role="tool",
                        content=f"Permission denied for {call.name}",
                        tool_call_id=call.id,
                        tool_name=call.name,
                    )
                )
                continue

            if decision.behavior == "ask" and not prompt_user(call):
                messages.append(
                    Message(
                        role="tool",
                        content=f"User rejected {call.name}",
                        tool_call_id=call.id,
                        tool_name=call.name,
                    )
                )
                continue

            result = tools.get(call.name).run(call.arguments, session.tool_context())
            messages.append(
                Message(
                    role="tool",
                    content=result.content,
                    tool_call_id=call.id,
                    tool_name=call.name,
                )
            )
```

## Build Order

### Phase 1: runnable skeleton

1. `types.py`
2. `config.py`
3. `cli.py`
4. `agent/model.py`
5. `agent/loop.py`

Exit criterion:

- one-shot prompt works with no tools

### Phase 2: tools and execution

1. `tools/base.py`
2. `tools/registry.py`
3. `tools/read_file.py`
4. `tools/write_file.py`
5. `tools/bash.py`

Exit criterion:

- model can call all three tools successfully

### Phase 3: safety and persistence

1. `safety/permissions.py`
2. `agent/transcript.py`
3. `agent/session.py`

Exit criterion:

- writes and shell commands require confirmation
- transcript saved locally

### Phase 4: REPL

1. add `agent repl`
2. keep conversation history in current session
3. print tool events cleanly

Exit criterion:

- interactive coding session works from terminal

## What to Borrow from Claude Code

Borrow:

- query loop structure
- tool registry model
- tool result feedback loop
- conservative safety defaults
- transcript persistence mindset

Do not borrow yet:

- giant initialization graph
- product telemetry stack
- feature gate infrastructure
- UI architecture
- MCP orchestration
- full permission classifier system
- memory extraction pipeline

## Engineering Constraints

- keep total core runtime under roughly 1,500 lines for v1
- use standard library where possible
- avoid async unless provider SDK forces it
- prefer explicit dataclasses over deep framework abstractions
- keep tools deterministic and testable

## Success Criteria

The MVP is successful if it can do all of these:

1. answer a plain question without tools
2. read a file and summarize it
3. inspect a repo with bash
4. create or overwrite a file after user approval
5. complete a 3-6 turn interactive CLI session

## Recommended Next Step

Implement the repository scaffold and the P0 interfaces first.
Do not start with advanced tools or prompt engineering.
The first milestone should be:

- `agent "read README.md and summarize it"`

If that works end-to-end with one provider and one tool, the architecture is valid.
