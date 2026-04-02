from __future__ import annotations

from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor

from mvp_agent.agent.tool_execution import ToolExecutionOutcome, execute_tool_call
from mvp_agent.safety.permissions import PermissionManager
from mvp_agent.tools.base import ToolContext, ToolDefinition
from mvp_agent.tools.registry import ToolRegistry
from mvp_agent.types import ToolCall, ToolResult


@dataclass(slots=True)
class ToolBatchResult:
    outcomes: list[ToolExecutionOutcome]


@dataclass(slots=True)
class ToolBatch:
    is_concurrency_safe: bool
    tool_calls: list[ToolCall]


def get_max_tool_use_concurrency() -> int:
    import os

    try:
        return max(1, int(os.environ.get("MVP_AGENT_MAX_TOOL_USE_CONCURRENCY", "4")))
    except ValueError:
        return 4


class ToolOrchestrator:
    def __init__(
        self,
        tools: ToolRegistry,
        permissions: PermissionManager,
        confirm_tool_call,
    ) -> None:
        self.tools = tools
        self.permissions = permissions
        self.confirm_tool_call = confirm_tool_call

    def partition_tool_calls(self, tool_calls: list[ToolCall]) -> list[ToolBatch]:
        batches: list[ToolBatch] = []
        for tool_call in tool_calls:
            tool = self.tools.get(tool_call.name)
            is_safe = self._is_concurrency_safe(tool, tool_call.arguments)
            if is_safe and batches and batches[-1].is_concurrency_safe:
                batches[-1].tool_calls.append(tool_call)
            else:
                batches.append(ToolBatch(is_concurrency_safe=is_safe, tool_calls=[tool_call]))
        return batches

    def run_batch(
        self,
        tool_calls: list[ToolCall],
        context: ToolContext,
    ) -> ToolBatchResult:
        outcomes: list[ToolExecutionOutcome] = []

        for batch in self.partition_tool_calls(tool_calls):
            if batch.is_concurrency_safe and len(batch.tool_calls) > 1:
                outcomes.extend(self._run_concurrent_batch(batch, context))
            else:
                outcomes.extend(self._run_serial_batch(batch, context))

        return ToolBatchResult(outcomes=outcomes)

    def _run_serial_batch(
        self,
        batch: ToolBatch,
        context: ToolContext,
    ) -> list[ToolExecutionOutcome]:
        return [self._run_single_tool_call(tool_call, context) for tool_call in batch.tool_calls]

    def _run_concurrent_batch(
        self,
        batch: ToolBatch,
        context: ToolContext,
    ) -> list[ToolExecutionOutcome]:
        max_workers = min(get_max_tool_use_concurrency(), len(batch.tool_calls))
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [
                executor.submit(self._run_single_tool_call, tool_call, context)
                for tool_call in batch.tool_calls
            ]
            # Preserve input order, even though execution is parallel.
            return [future.result() for future in futures]

    def _run_single_tool_call(
        self,
        tool_call: ToolCall,
        context: ToolContext,
    ) -> ToolExecutionOutcome:
        tool = self.tools.get(tool_call.name)
        permission = self.permissions.check_tool_call(tool_call.name, tool_call.arguments, tool)

        if permission.behavior == "deny":
            return ToolExecutionOutcome(
                tool_call=tool_call,
                result=ToolResult(content=f"Permission denied: {permission.reason}", success=False),
                permission_decision=permission,
            )

        if permission.behavior == "ask":
            approved = self.confirm_tool_call(tool, tool_call.arguments, permission.reason)
            if not approved:
                return ToolExecutionOutcome(
                    tool_call=tool_call,
                    result=ToolResult(content="User rejected tool call.", success=False),
                    permission_decision=permission,
                )

        outcome = execute_tool_call(tool, tool_call, context)
        outcome.permission_decision = permission
        return outcome

    def _is_concurrency_safe(self, tool: ToolDefinition, args: dict) -> bool:
        try:
            return bool(tool.is_concurrency_safe(args))
        except Exception:
            return False
