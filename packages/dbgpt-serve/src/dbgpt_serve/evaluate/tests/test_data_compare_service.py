"""Controls for the benchmark result comparison (execution match).

A text-to-SQL answer is scored by comparing the rows its SQL returns with the
rows of the standard answer. These tests pin what the comparison treats as
equal on purpose (number scale, NULL spelling, column order) and check that
answers which only look like the standard one are not scored as right.
"""

from typing import Dict, List

import pytest

from ..service.benchmark.data_compare_service import DataCompareService
from ..service.benchmark.models import (
    AnswerExecuteModel,
    DataCompareResultEnum,
    DataCompareStrategyConfig,
)

RIGHT = DataCompareResultEnum.RIGHT
WRONG = DataCompareResultEnum.WRONG


def _compare(
    standard: Dict[str, List[str]],
    target: Dict[str, List[str]],
    order_by: bool = True,
    strategy: str = "EXACT_MATCH",
) -> DataCompareResultEnum:
    model = AnswerExecuteModel(
        serialNo=1,
        analysisModelId="m",
        question="q",
        llmOutput=None,
        executeResult=None,
        strategyConfig=DataCompareStrategyConfig(
            strategy=strategy, order_by=order_by, standard_result=[standard]
        ),
    )
    return DataCompareService().compare(model, target).compare_result


STANDARD = {"city": ["Paris", "Rome"], "sales": ["10", "20"]}


def test_identical_result_is_right():
    assert _compare(STANDARD, {"city": ["Paris", "Rome"], "sales": ["10", "20"]}) == (
        RIGHT
    )


def test_wrong_value_is_wrong():
    assert _compare(STANDARD, {"city": ["Paris", "Rome"], "sales": ["10", "21"]}) == (
        WRONG
    )


def test_column_names_and_order_are_ignored():
    assert _compare(STANDARD, {"s": ["10", "20"], "c": ["Paris", "Rome"]}) == RIGHT


def test_row_order_matters_when_the_case_is_ordered():
    target = {"city": ["Rome", "Paris"], "sales": ["20", "10"]}
    assert _compare(STANDARD, target, order_by=True) == WRONG
    assert _compare(STANDARD, target, order_by=False) == RIGHT


def test_unordered_compare_keeps_rows_together():
    # Each column holds the right values, but the rows pair them up wrongly.
    target = {"city": ["Paris", "Rome"], "sales": ["20", "10"]}
    assert _compare(STANDARD, target, order_by=False) == WRONG


def test_unordered_compare_counts_duplicate_rows():
    assert _compare({"a": ["1", "1"]}, {"a": ["1"]}, order_by=False) == WRONG
    assert _compare({"a": ["1"]}, {"a": ["1", "1"]}, order_by=False) == WRONG


def test_missing_row_is_wrong():
    assert _compare(STANDARD, {"city": ["Paris"], "sales": ["10"]}) == WRONG


def test_extra_column_depends_on_strategy():
    target = {"city": ["Paris", "Rome"], "sales": ["10", "20"], "n": ["1", "2"]}
    assert _compare(STANDARD, target, strategy="EXACT_MATCH") == WRONG
    assert _compare(STANDARD, target, strategy="CONTAIN_MATCH") == RIGHT


def test_missing_target_is_failed():
    assert _compare(STANDARD, None) == DataCompareResultEnum.FAILED


@pytest.mark.parametrize(
    "standard, target",
    [
        # Numbers are compared at two decimal places.
        ("1", "1.0"),
        ("1", "1.00"),
        ("0.125", "0.13"),
        # NULL, an empty string and the text "null" are one value (#2967).
        (None, ""),
        (None, "null"),
        # Booleans from different drivers.
        ("true", "1"),
        ("False", "0"),
    ],
)
def test_values_equal_by_design(standard, target):
    assert _compare({"v": [standard]}, {"v": [target]}) == RIGHT


@pytest.mark.parametrize(
    "standard, target",
    [
        ("1", "1.01"),
        ("10", "100"),
        ("0", ""),
        ("Paris", "paris"),
    ],
)
def test_values_that_only_look_alike_are_wrong(standard, target):
    assert _compare({"v": [standard]}, {"v": [target]}) == WRONG


def test_any_standard_answer_may_match():
    model = AnswerExecuteModel(
        serialNo=1,
        analysisModelId="m",
        question="q",
        llmOutput=None,
        executeResult=None,
        strategyConfig=DataCompareStrategyConfig(
            strategy="EXACT_MATCH",
            standard_result=[{"v": ["1"]}, {"v": ["2"]}],
        ),
    )
    service = DataCompareService()
    assert service.compare(model, {"v": ["2"]}).compare_result == RIGHT
    assert service.compare(model, {"v": ["3"]}).compare_result == WRONG


@pytest.mark.parametrize("order_by", [True, False])
def test_rows_are_not_merged_through_commas(order_by):
    # GROUP_CONCAT returns one row; listing the names returns two rows.
    standard = {"names": ["Alice,Bob"]}
    assert _compare(standard, {"names": ["Alice", "Bob"]}, order_by=order_by) == (WRONG)
    assert _compare({"n": ["a,b", "c"]}, {"n": ["a", "b,c"]}, order_by=order_by) == (
        WRONG
    )


def test_empty_column_is_not_a_single_null_row():
    assert _compare({"v": [None]}, {"v": []}) == WRONG


@pytest.mark.parametrize("strategy", ["EXACT_MATCH", "CONTAIN_MATCH"])
def test_each_standard_column_needs_its_own_target_column(strategy):
    standard = {"low": ["1", "2"], "high": ["1", "2"]}
    assert _compare(standard, {"low": ["1", "2"]}, strategy=strategy) == WRONG
    assert (
        _compare(standard, {"a": ["1", "2"], "b": ["1", "2"]}, strategy=strategy)
        == RIGHT
    )


@pytest.mark.parametrize(
    "target",
    [
        {"a": ["1", "2", "1"], "b": ["y", "x", "x"]},
        {"b": ["x", "y", "x"], "a": ["2", "1", "1"]},
        {"a": ["1", "1", "2"], "b": ["y", "x", "x"]},
    ],
)
def test_unordered_compare_accepts_permuted_rows_with_ties(target):
    # Every column has repeated values, so sorting on one column alone
    # leaves the rows in different orders.
    standard = {"a": ["1", "1", "2"], "b": ["x", "y", "x"]}
    assert _compare(standard, target, order_by=False) == RIGHT


def test_unordered_compare_with_ties_still_rejects_other_rows():
    standard = {"a": ["1", "1", "2"], "b": ["x", "y", "x"]}
    target = {"a": ["1", "1", "2"], "b": ["x", "x", "y"]}
    assert _compare(standard, target, order_by=False) == WRONG
