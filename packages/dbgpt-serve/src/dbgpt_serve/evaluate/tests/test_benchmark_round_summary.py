"""Exercise the shared XLSX file used for successive benchmark rounds."""

import json

from openpyxl import load_workbook

from ..service.benchmark.ext.excel_file_parse import ExcelFileParseService
from ..service.benchmark.models import DataCompareResultEnum, RoundAnswerConfirmModel


def _answer(model, result):
    return RoundAnswerConfirmModel(
        serialNo=1,
        analysisModelId="test",
        question="How many orders?",
        selfDefineTags=None,
        prompt=None,
        llmCode=model,
        compareResult=DataCompareResultEnum(result),
    )


def _summary(service, path, round_id):
    return json.loads(
        service.summary_and_write_multi_round_benchmark_result(path, round_id)
    )


def test_summary_counts_only_the_requested_round(tmp_path):
    service = ExcelFileParseService()
    path = str(tmp_path / "results.xlsx")
    # The dispatcher appends each model separately to the same workbook.
    service.write_data_compare_result(path, 1, [_answer("a", "RIGHT")], True, 1)
    service.write_data_compare_result(path, 1, [_answer("b", "FAILED")], True, 1)
    service.write_data_compare_result(path, 2, [_answer("a", "WRONG")], True, 1)

    assert _summary(service, path, 2) == [
        dict(llmCode="a", right=0, wrong=1, failed=0, exception=0)
    ]
    assert _summary(service, path, 1) == [
        dict(llmCode="a", right=1, wrong=0, failed=0, exception=0),
        dict(llmCode="b", right=0, wrong=0, failed=1, exception=0),
    ]
    assert _summary(service, path, 3) == []


def test_legacy_workbook_then_append_a_tagged_round(tmp_path):
    service = ExcelFileParseService()
    path = str(tmp_path / "legacy.xlsx")
    service.write_data_compare_result(path, 1, [_answer("a", "RIGHT")], True, 1)
    workbook = load_workbook(path)
    sheet = workbook["benchmark_compare_result"]
    if sheet.cell(1, sheet.max_column).value == "roundId":
        sheet.delete_cols(sheet.max_column)
    workbook.save(path)
    workbook.close()

    assert _summary(service, path, 1)[0]["right"] == 1
    service.write_data_compare_result(path, 2, [_answer("a", "EXCEPTION")], True, 1)
    assert _summary(service, path, 2) == [
        dict(llmCode="a", right=0, wrong=0, failed=0, exception=1)
    ]
