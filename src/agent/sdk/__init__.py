"""Customer support resolution agent built on the Claude Agent SDK.

- tools.py   in-process MCP server exposing the support tools
- hooks.py   PreToolUse policy hook (payments, returns, billing disputes)
- agent.py   ClaudeAgentOptions + run() entry point
"""
from .agent import SdkAgentResult, build_options, run

__all__ = ["SdkAgentResult", "build_options", "run"]
