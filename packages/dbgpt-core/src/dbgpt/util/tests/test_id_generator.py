from dbgpt.util import id_generator


def test_generated_id_round_trip(monkeypatch):
    # Both supported versions bind time in the generator's defining module.
    generator = id_generator.SnowflakeGenerator
    monkeypatch.setattr(f"{generator.__module__}.time", lambda: 1_700_000_000)
    monkeypatch.setattr(id_generator, "_GLOBAL_GENERATOR", generator(7))

    generated = id_generator.new_id()
    parsed = id_generator.parse(generated)
    assert parsed.instance == 7
    assert parsed.timestamp == 1_700_000_000_000
    assert parsed.value == generated
