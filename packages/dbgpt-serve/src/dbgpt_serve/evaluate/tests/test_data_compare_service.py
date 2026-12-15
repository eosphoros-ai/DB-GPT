"""Controls for the benchmark result comparison (execution match).

A text-to-SQL answer is scored by comparing the rows its SQL returns with the
rows of the standard answer. These tests pin what the comparison treats as
equal on purpose (number scale, NULL spelling, column order) and check that
answers which only look like the standard one are not scored as right.
"""

import random
import sys
from collections import Counter
from itertools import permutations
from typing import Dict, List

import pytest

from ..service.benchmark import data_compare_service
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


@pytest.mark.parametrize("extra", [["0", "", ""], ["3", "2", "1"], ["1", "2", "3"]])
def test_extra_column_does_not_change_an_unordered_contain_match(extra):
    standard = {"a": ["1", "1", "2"], "b": ["x", "y", "x"]}
    target = {**standard, "extra": extra}
    assert _compare(standard, target, False, "CONTAIN_MATCH") == RIGHT
    assert _compare(standard, target, False, "EXACT_MATCH") == WRONG


@pytest.mark.parametrize("strategy", ["EXACT_MATCH", "CONTAIN_MATCH"])
@pytest.mark.parametrize("columns", list(permutations("abc")))
def test_unordered_verdict_does_not_depend_on_column_order(columns, strategy):
    # All three columns hold the same values, so none of them identifies itself.
    standard = {
        "a": ["0", "0", "1", "2"],
        "b": ["0", "1", "0", "2"],
        "c": ["1", "0", "2", "0"],
    }
    same_rows = {name: standard[name] for name in columns}
    assert _compare(standard, same_rows, False, strategy) == RIGHT
    other_rows = {**same_rows, "c": ["0", "1", "2", "0"]}
    assert _compare(standard, other_rows, False, strategy) == WRONG


def test_unordered_compare_tries_every_matching_target_column():
    standard = {
        "c0": ["0", "0", "1"],
        "c1": ["0", "1", "0"],
        "c2": ["1", "0", "0"],
        "c3": ["1", "0", "0"],
    }
    target = {
        "c0": ["1", "0", "0"],
        "c1": ["0", "0", "1"],
        "c2": ["0", "1", "0"],
        "c3": ["0", "0", "1"],
    }
    assert _compare(standard, target, order_by=False) == RIGHT


@pytest.mark.parametrize("strategy", ["EXACT_MATCH", "CONTAIN_MATCH"])
def test_unordered_compare_agrees_with_brute_force(strategy):
    rng = random.Random(0)
    seen = set()
    for _ in range(2000):
        n_rows, n_std = rng.randint(1, 4), rng.randint(1, 4)
        n_tgt = n_std + rng.randint(0, 1)
        std = [[rng.choice("01") for _ in range(n_rows)] for _ in range(n_std)]
        if rng.random() < 0.5:
            rows = rng.sample(range(n_rows), n_rows)
            tgt = [[col[i] for i in rows] for col in std]
            tgt += [[rng.choice("01") for _ in rows] for _ in range(n_tgt - n_std)]
            rng.shuffle(tgt)
        else:
            tgt = [[rng.choice("01") for _ in range(n_rows)] for _ in range(n_tgt)]
        found = any(
            Counter(zip(*std)) == Counter(zip(*chosen))
            for chosen in permutations(tgt, n_std)
        )
        if strategy == "EXACT_MATCH":
            found = found and n_tgt == n_std
        expected = RIGHT if found else WRONG
        seen.add(expected)
        verdict = _compare(
            {f"s{i}": col for i, col in enumerate(std)},
            {f"t{i}": col for i, col in enumerate(tgt)},
            order_by=False,
            strategy=strategy,
        )
        assert verdict == expected, (std, tgt)
    assert seen == {RIGHT, WRONG}


@pytest.mark.parametrize("strategy", ["EXACT_MATCH", "CONTAIN_MATCH"])
def test_unordered_compare_handles_more_columns_than_the_recursion_limit(strategy):
    n_columns = sys.getrecursionlimit() + 100
    standard = {f"c{i}": [str(i), str(i + 1)] for i in range(n_columns)}
    shuffled = {name: col[::-1] for name, col in reversed(standard.items())}
    assert _compare(standard, shuffled, False, strategy) == RIGHT
    # The last column pairs its rows the other way round.
    other_rows = {**shuffled, "c0": ["0", "1"]}
    assert _compare(standard, other_rows, False, strategy) == WRONG


def test_unordered_compare_stops_searching_when_columns_stay_ambiguous(monkeypatch):
    monkeypatch.setattr(data_compare_service, "MAX_COLUMN_MATCH_STEPS", 1)
    standard = {"a": ["0", "1"], "b": ["1", "0"]}
    model = AnswerExecuteModel(
        serialNo=1,
        analysisModelId="m",
        question="q",
        llmOutput=None,
        executeResult=None,
        strategyConfig=DataCompareStrategyConfig(
            strategy="EXACT_MATCH", order_by=False, standard_result=[standard]
        ),
    )
    result = DataCompareService().compare(model, standard)
    assert result.compare_result == DataCompareResultEnum.EXCEPTION
