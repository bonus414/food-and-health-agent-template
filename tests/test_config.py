def test_config_defaults_load():
    from core import config
    assert config.CLAUDE_MODEL  # has a default
    assert config.USDA_API_KEY == "DEMO_KEY"  # default when unset
    assert config.NUTRITION_LOOKUP is True     # default "on"
