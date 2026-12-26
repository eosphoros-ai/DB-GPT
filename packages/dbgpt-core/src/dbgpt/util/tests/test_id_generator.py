from dbgpt.util.id_generator import new_id, parse


def test_generated_id_round_trip():
    generated = new_id()
    assert isinstance(generated, int)
    assert parse(generated).value == generated
