from __future__ import annotations

from mvp_agent.config import PermissionMode
from mvp_agent.tools.base import ToolDefinition
from mvp_agent.types import PermissionDecision


DANGEROUS_PATTERNS = (
    "rm -rf",
    "sudo ",
    "git reset --hard",
    "git push",
    "chmod -R",
    "curl ",
)


class PermissionManager:
    def __init__(self, mode: PermissionMode) -> None:
        self.mode = mode

    def check_tool_call(self, tool_name: str, args: dict, tool: ToolDefinition | None = None) -> PermissionDecision:
        if self.mode == "allow_all":
            return PermissionDecision("allow", "allow_all mode")

        if self.mode == "read_only":
            if tool and tool.is_read_only(args):
                return PermissionDecision("allow", "read-only tool")
            return PermissionDecision("deny", "read_only mode blocks writes and shell commands")

        if tool and tool.is_read_only(args):
            return PermissionDecision("allow", "read-only tool")

        if tool_name == "bash":
            command = str(args.get("command", ""))
            if any(pattern in command for pattern in DANGEROUS_PATTERNS):
                return PermissionDecision("ask", "dangerous shell command")
            if self.mode == "ask_on_dangerous":
                return PermissionDecision("allow", "non-dangerous shell command")
            return PermissionDecision("ask", "shell commands require confirmation")

        if tool_name == "write_file":
            if self.mode in {"ask_on_write", "ask_on_dangerous"}:
                return PermissionDecision("ask", "file writes require confirmation")

        if tool_name == "edit_file":
            if self.mode in {"ask_on_write", "ask_on_dangerous"}:
                return PermissionDecision("ask", "file edits require confirmation")

        return PermissionDecision("ask", "default confirmation rule")
