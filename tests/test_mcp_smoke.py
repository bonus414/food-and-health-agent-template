"""Parity test: every core.tools.TOOL_DISPATCH name must be registered as an MCP tool.

This test guards against drift between the core tool registry and the Hermes
Level 3 MCP server. If a tool is added to core/tools.py but not wired into
deploy/hermes-local/mcp_server.py, this test fails loudly.
"""
import sys
import os

# Make deploy/hermes-local importable as mcp_server
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "deploy", "hermes-local"))


def test_every_core_tool_is_registered_as_mcp_tool():
    import mcp_server
    from core import tools as ct
    # Discover registered MCP tool names via FastMCP.list_tools() (async).
    # This is the canonical public API on mcp 1.x: returns a list of Tool
    # objects each with a .name attribute.
    import asyncio
    registered = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert set(ct.TOOL_DISPATCH) <= registered, (
        f"missing from MCP: {set(ct.TOOL_DISPATCH) - registered}"
    )
