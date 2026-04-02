from __future__ import annotations

import queue
import subprocess
import threading
import time

from mvp_agent.tools.base import ToolContext, ToolDefinition, build_tool
from mvp_agent.types import ToolResult


def _validate(args: dict, context: ToolContext) -> tuple[bool, str | None]:
    del context
    command = str(args.get("command", "")).strip()
    if not command:
        return False, "command is required"
    return True, None


def _run(args: dict, context: ToolContext) -> ToolResult:
    timeout = int(args.get("timeout", 15))
    command = args["command"]
    started_at = time.monotonic()
    if context.report_progress:
        context.report_progress(
            "bash",
            {
                "event": "start",
                "command": command,
                "timeout": timeout,
            },
        )

    process = subprocess.Popen(
        command,
        cwd=context.cwd,
        shell=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        bufsize=1,
    )
    output_queue: queue.Queue[tuple[str, str | None]] = queue.Queue()

    def _reader(stream_name: str, pipe) -> None:
        try:
            assert pipe is not None
            for line in iter(pipe.readline, ""):
                output_queue.put((stream_name, line))
        finally:
            if pipe is not None:
                pipe.close()
            output_queue.put((stream_name, None))

    threads = [
        threading.Thread(target=_reader, args=("stdout", process.stdout), daemon=True),
        threading.Thread(target=_reader, args=("stderr", process.stderr), daemon=True),
    ]
    for thread in threads:
        thread.start()

    stdout_chunks: list[str] = []
    stderr_chunks: list[str] = []
    closed_streams = 0
    last_heartbeat_at = started_at
    timed_out = False

    while closed_streams < 2:
        elapsed = time.monotonic() - started_at
        if elapsed > timeout:
            timed_out = True
            process.kill()
            if context.report_progress:
                context.report_progress(
                    "bash",
                    {
                        "event": "timeout",
                        "elapsed_seconds": elapsed,
                    },
                )
            break

        try:
            stream_name, chunk = output_queue.get(timeout=0.2)
        except queue.Empty:
            now = time.monotonic()
            if context.report_progress and now - last_heartbeat_at >= 2:
                context.report_progress(
                    "bash",
                    {
                        "event": "heartbeat",
                        "elapsed_seconds": now - started_at,
                    },
                )
                last_heartbeat_at = now
            continue

        if chunk is None:
            closed_streams += 1
            continue

        if stream_name == "stdout":
            stdout_chunks.append(chunk)
        else:
            stderr_chunks.append(chunk)

        if context.report_progress:
            context.report_progress(
                "bash",
                {
                    "event": "output",
                    "stream": stream_name,
                    "text": chunk,
                    "elapsed_seconds": time.monotonic() - started_at,
                },
            )

    return_code = process.wait()
    for thread in threads:
        thread.join(timeout=0.2)

    stdout_full = "".join(stdout_chunks)
    stderr_full = "".join(stderr_chunks)
    stdout = stdout_full[: context.config.max_tool_result_chars]
    stderr = stderr_full[:1000]
    content = (
        f"exit_code={return_code}\n"
        f"stdout:\n{stdout}\n"
        f"stderr:\n{stderr}"
    )
    if timed_out:
        content = f"Command timed out after {timeout}s.\n{content}"

    if context.report_progress:
        context.report_progress(
            "bash",
            {
                "event": "complete",
                "exit_code": return_code,
                "elapsed_seconds": time.monotonic() - started_at,
            },
        )

    return ToolResult(
        content=content,
        success=(return_code == 0 and not timed_out),
        truncated=len(stdout_full) > len(stdout),
        metadata={"exit_code": return_code, "timed_out": timed_out},
    )


def _is_destructive(args: dict) -> bool:
    command = str(args.get("command", ""))
    return any(token in command for token in ("rm ", "mv ", "git reset", "git push", "chmod ", "sudo "))


BashTool: ToolDefinition = build_tool(
    name="bash",
    description="Run a shell command in the current workspace.",
    input_schema={
        "type": "object",
        "properties": {
            "command": {"type": "string"},
            "timeout": {"type": "integer"},
        },
        "required": ["command"],
    },
    run=_run,
    validate_input=_validate,
    is_read_only=lambda _args: False,
    requires_confirmation=lambda _args: True,
    is_concurrency_safe=lambda _args: False,
    is_destructive=_is_destructive,
    interrupt_behavior=lambda: "cancel",
    user_facing_name=lambda args: f"Bash {str(args.get('command', ''))[:40]}".strip(),
)
