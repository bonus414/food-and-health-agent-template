from core import tools

def test_registry_names_match_dispatch():
    schema_names = {t["name"] for t in tools.TOOL_SCHEMAS}
    assert schema_names == set(tools.TOOL_DISPATCH)

def test_dispatch_unknown_tool_is_safe():
    assert "error" in tools.dispatch("nope", {})

def test_level1_tools_subset():
    assert set(tools.LEVEL1_TOOLS) <= set(tools.TOOL_DISPATCH)
