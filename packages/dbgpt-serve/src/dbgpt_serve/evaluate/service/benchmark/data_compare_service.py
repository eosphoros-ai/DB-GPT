import hashlib
import json
from collections import Counter, defaultdict
from copy import deepcopy
from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, List, Optional, Tuple

from .models import (
    AnswerExecuteModel,
    DataCompareResult,
    DataCompareResultEnum,
    DataCompareStrategyConfig,
)


def md5_list(values: List[str]) -> str:
    # Serialize as a JSON list so the row count and the value boundaries are
    # part of the hash: ["a,b"] and ["a", "b"] must not collide.
    s = json.dumps([v if v is not None else "" for v in values], ensure_ascii=False)
    return hashlib.md5(s.encode("utf-8")).hexdigest()


def accurate_decimal(
    table: Dict[str, List[str]], scale: int = 2
) -> Dict[str, List[str]]:
    out = {}
    for k, col in table.items():
        new_col = []
        for v in col:
            if v is None:
                new_col.append("")
                continue

            vs_raw = str(v)
            vs_lower = vs_raw.lower()

            # Null 字符串处理
            if vs_lower == "null":
                new_col.append("")
                continue

            # 布尔值处理
            # 将 True/False 统一转为 1/0，解决不同数据库驱动返回类型不一致的问题
            if vs_lower == "true":
                vs = "1"
            elif vs_lower == "false":
                vs = "0"
            else:
                vs = vs_raw

            try:
                d = Decimal(vs)
                new_col.append(
                    str(d.quantize(Decimal("1." + "0" * scale), rounding=ROUND_HALF_UP))
                )
            except Exception:
                new_col.append(vs)
        out[k] = new_col
    return out


# Upper bound on the column pairs tried for one unordered comparison. Real
# results need about one try per column; only tables with many columns that hold
# the same values in different rows can need more.
MAX_COLUMN_MATCH_STEPS = 10000


class ColumnMatchLimitError(Exception):
    """The columns of two results are too ambiguous to match."""


def contains_same_rows(std: List[List[str]], tgt: List[List[str]]) -> bool:
    """Check if some target columns hold the standard rows, in any row order.

    Each standard column is paired with its own target column. Rows are compared
    on the paired columns only, so neither an extra target column nor the column
    order can change the answer.

    Raises:
        ColumnMatchLimitError: If no answer is found within
            ``MAX_COLUMN_MATCH_STEPS`` tries.
    """
    if not std or len({len(col) for col in std + tgt}) != 1:
        return False

    tgt_by_values = defaultdict(list)
    for idx, col in enumerate(tgt):
        tgt_by_values[tuple(sorted(col))].append(idx)
    pairs = [(col, tgt_by_values.get(tuple(sorted(col)), [])) for col in std]
    # Start with the columns that have the fewest candidates.
    pairs.sort(key=lambda pair: len(pair[1]))
    used = set()
    steps = 0

    def options(depth: int, std_rows: List[int], tgt_rows: List[int]):
        """Yield each target column that can pair with the standard one at depth.

        Two rows have the same number when they agree on all paired columns.
        """
        nonlocal steps
        std_col, candidates = pairs[depth]
        tried = set()
        for idx in candidates:
            tgt_col = tuple(tgt[idx])
            if idx in used or tgt_col in tried:
                continue
            tried.add(tgt_col)
            steps += 1
            if steps > MAX_COLUMN_MATCH_STEPS:
                raise ColumnMatchLimitError(
                    f"no column match within {MAX_COLUMN_MATCH_STEPS} tries"
                )
            numbers: Dict[Tuple[int, str], int] = {}
            next_std = [
                numbers.setdefault(row, len(numbers)) for row in zip(std_rows, std_col)
            ]
            next_tgt = [
                numbers.setdefault(row, len(numbers)) for row in zip(tgt_rows, tgt_col)
            ]
            if Counter(next_std) == Counter(next_tgt):
                yield idx, next_std, next_tgt

    # Depth-first search with its own stack, so a wide table does not reach
    # Python's recursion limit. ``chosen`` holds the pick of each finished depth.
    start = [0] * len(std[0])
    stack = [options(0, start, start)]
    chosen: List[int] = []
    while stack:
        if len(chosen) == len(stack):
            used.discard(chosen.pop())
        option = next(stack[-1], None)
        if option is None:
            stack.pop()
            continue
        if len(stack) == len(pairs):
            return True
        idx, next_std, next_tgt = option
        used.add(idx)
        chosen.append(idx)
        stack.append(options(len(stack), next_std, next_tgt))
    return False


class DataCompareService:
    def compare(
        self,
        standard_model: AnswerExecuteModel,
        target_result: Optional[Dict[str, List[str]]],
    ) -> DataCompareResult:
        if target_result is None:
            return DataCompareResult.failed("targetResult is null")
        cfg: DataCompareStrategyConfig = (
            standard_model.strategyConfig
            or DataCompareStrategyConfig(
                strategy="EXACT_MATCH", order_by=True, standard_result=None
            )
        )
        if not cfg.standard_result:
            return DataCompareResult.failed("leftResult is null")

        # 对每个标准答案都进行对比，只要包含了一个标准答案，即认为结果正确，否则结果错误
        undecided: Optional[DataCompareResult] = None
        for std in cfg.standard_result:
            if not isinstance(std, dict):
                continue
            std_fmt = accurate_decimal(deepcopy(std), 2)
            tgt_fmt = accurate_decimal(deepcopy(target_result), 2)
            if cfg.order_by:
                res = self._compare_ordered(std_fmt, cfg, tgt_fmt)
            else:
                try:
                    res = self._compare_unordered(std_fmt, cfg, tgt_fmt)
                except ColumnMatchLimitError as e:
                    # Undecided is not WRONG, but another standard may match.
                    undecided = DataCompareResult.exception(
                        f"compareResult Exception! {e}"
                    )
                    continue
            if res.compare_result == DataCompareResultEnum.RIGHT:
                return res
        return undecided or DataCompareResult.wrong("compareResult wrong!")

    def _compare_ordered(
        self,
        std: Dict[str, List[str]],
        cfg: DataCompareStrategyConfig,
        tgt: Dict[str, List[str]],
    ) -> DataCompareResult:
        try:
            # Count the columns instead of collecting them in a set, so two
            # equal standard columns need two matching target columns.
            std_md5 = Counter(
                md5_list(["" if v is None else str(v) for v in col_vals])
                for col_vals in std.values()
            )
            tgt_md5 = Counter(
                md5_list(["" if v is None else str(v) for v in col_vals])
                for col_vals in tgt.values()
            )

            if tgt_md5 == std_md5:
                return DataCompareResult.right("compareResult success!")

            if not std_md5 - tgt_md5:
                if cfg.strategy == "EXACT_MATCH":
                    return DataCompareResult.failed("compareResult failed!")
                elif cfg.strategy == "CONTAIN_MATCH":
                    return DataCompareResult.right("compareResult success!")
            return DataCompareResult.wrong("compareResult wrong!")
        except Exception as e:
            return DataCompareResult.exception(f"compareResult Exception! {e}")

    def _compare_unordered(
        self,
        std: Dict[str, List[str]],
        cfg: DataCompareStrategyConfig,
        tgt: Dict[str, List[str]],
    ) -> DataCompareResult:
        try:
            std_cols = [["" if v is None else str(v) for v in c] for c in std.values()]
            tgt_cols = [["" if v is None else str(v) for v in c] for c in tgt.values()]
            if contains_same_rows(std_cols, tgt_cols):
                if len(std_cols) == len(tgt_cols) or cfg.strategy == "CONTAIN_MATCH":
                    return DataCompareResult.right("compareResult success!")
                return DataCompareResult.failed("compareResult failed!")
            return DataCompareResult.wrong("compareResult wrong!")
        except ColumnMatchLimitError:
            raise
        except Exception as e:
            return DataCompareResult.exception(f"compareResult Exception! {e}")

    def compare_json_by_config(
        self, standard_answer: str, answer: str, compare_config: Dict[str, str]
    ) -> DataCompareResult:
        try:
            if not standard_answer or not answer:
                return DataCompareResult.failed("standardAnswer or answer is null")
            ans = json.loads(answer)
            for k, strat in compare_config.items():
                if k not in ans:
                    return DataCompareResult.wrong("key missing")
                if strat in ("FULL_TEXT", "ARRAY"):
                    if str(ans[k]) != "ok":
                        return DataCompareResult.wrong("value mismatch")
                elif strat == "DAL":
                    return DataCompareResult.failed("DAL compare not supported in mock")
                else:
                    return DataCompareResult.failed(f"unknown strategy {strat}")
            return DataCompareResult.right("json compare success")
        except Exception as e:
            return DataCompareResult.exception(f"compareJsonByConfig Exception! {e}")
