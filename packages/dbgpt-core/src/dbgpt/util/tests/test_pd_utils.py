import pandas as pd
import pytest

from dbgpt.util.pd_utils import df_to_markdown


@pytest.mark.parametrize("index", [False, True])
def test_df_to_markdown_preserves_integer_precision(index):
    df = pd.DataFrame({"id": [9007199254740993], "score": [0.5]}, index=["row"])

    markdown = df_to_markdown(df, index=index)

    prefix = "| row |" if index else "|"
    assert markdown.splitlines()[-1] == f"{prefix} 9007199254740993 | 0.5 |"
