from dbgpt.agent.core.profile import ProfileConfig


def test_create_profile_caches_per_config():
    reviewer = ProfileConfig(name="Alice", role="reviewer")
    writer = ProfileConfig(name="Bob", role="writer")

    profile = reviewer.create_profile()
    assert reviewer.create_profile() is profile
    assert profile.role == "reviewer"
    assert writer.create_profile().role == "writer"
