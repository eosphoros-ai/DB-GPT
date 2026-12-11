import pytest

from dbgpt.core import Chunk
from dbgpt.rag.text_splitter.text_splitter import (
    CharacterTextSplitter,
    MarkdownHeaderTextSplitter,
    SeparatorTextSplitter,
    _markdown_code_lines,
)


def test_md_header_text_splitter() -> None:
    """unit test markdown splitter by header"""

    markdown_document = (
        "# dbgpt\n\n"
        "    ## description\n\n"
        "my name is dbgpt\n\n"
        " ## content\n\n"
        "my name is aries"
    )
    headers_to_split_on = [
        ("#", "Header 1"),
        ("##", "Header 2"),
    ]
    markdown_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=headers_to_split_on,
    )
    output = markdown_splitter.split_text(markdown_document)
    expected_output = [
        Chunk(
            content='"dbgpt-description": my name is dbgpt',
            metadata={"Header 1": "dbgpt", "Header 2": "description"},
        ),
        Chunk(
            content='"dbgpt-content": my name is aries',
            metadata={"Header 1": "dbgpt", "Header 2": "content"},
        ),
    ]
    assert [output.content for output in output] == [
        output.content for output in expected_output
    ]


def test_merge_splits() -> None:
    """Test merging splits with a given separator."""
    splitter = CharacterTextSplitter(separator=" ", chunk_size=9, chunk_overlap=2)
    splits = ["foo", "bar", "baz"]
    expected_output = ["foo bar", "baz"]
    output = splitter._merge_splits(splits, separator=" ")
    assert output == expected_output


def test_md_header_text_splitter_ignores_headers_in_bare_code_fence() -> None:
    """A "#" line inside a fence without a language tag is not a header."""
    markdown_document = (
        "# Install\n"
        "Run the following:\n"
        "```\n"
        "# create a virtual env\n"
        "python -m venv .venv\n"
        "```\n"
        "Done."
    )
    output = MarkdownHeaderTextSplitter().split_text(markdown_document)
    assert [chunk.content for chunk in output] == [
        '"Install": Run the following:\n```\n# create a virtual env\n'
        "python -m venv .venv\n```\nDone."
    ]
    assert [chunk.metadata for chunk in output] == [{"Header1": "Install"}]


def test_md_header_text_splitter_ignores_headers_in_tilde_code_fence() -> None:
    """A "#" line inside a "~~~" fence is not a header."""
    markdown_document = (
        "# Install\n"
        "Run the following:\n"
        "~~~\n"
        "# create a virtual env\n"
        "python -m venv .venv\n"
        "```\n"
        "~~~\n"
        "Done."
    )
    output = MarkdownHeaderTextSplitter().split_text(markdown_document)
    assert [chunk.content for chunk in output] == [
        '"Install": Run the following:\n~~~\n# create a virtual env\n'
        "python -m venv .venv\n```\n~~~\nDone."
    ]
    assert [chunk.metadata for chunk in output] == [{"Header1": "Install"}]


def test_md_header_text_splitter_code_fence_closes_only_on_matching_fence() -> None:
    """A shorter fence inside a longer one does not close the code block."""
    markdown_document = (
        "# Writing docs\n"
        "Show a code block like this:\n"
        "````markdown\n"
        "```\n"
        "# not a header\n"
        "```\n"
        "````\n"
        "## Next\n"
        "That's all."
    )
    output = MarkdownHeaderTextSplitter().split_text(markdown_document)
    assert [chunk.content for chunk in output] == [
        '"Writing docs": Show a code block like this:\n````markdown\n```\n'
        "# not a header\n```\n````",
        '"Writing docs-Next": That\'s all.',
    ]
    assert [chunk.metadata for chunk in output] == [
        {"Header1": "Writing docs"},
        {"Header1": "Writing docs", "Header2": "Next"},
    ]


@pytest.mark.parametrize(
    "markdown_document, expected_metadata",
    [
        # A fence indented four or more spaces is indented code, not a fence
        (
            "# A\n    ~~~\n## B\nbody",
            [{"Header1": "A"}, {"Header1": "A", "Header2": "B"}],
        ),
        (
            "# A\nintro\n\n    ~~~\n\n# B\nbody",
            [{"Header1": "A"}, {"Header1": "B"}],
        ),
        # ... and doesn't close a code block
        (
            "# A\n```\n    ````\n# comment\n```\n# B\nbody",
            [{"Header1": "A"}, {"Header1": "B"}],
        ),
        ("# A\n````\nx\n    ````\n# literal\n````", [{"Header1": "A"}]),
        # A backtick fence can't have a backtick in its info string
        (
            "# A\n```` ``` ````\n```sh\n# comment\n```\n# B\nbody",
            [{"Header1": "A"}, {"Header1": "B"}],
        ),
        # A fence in a list item closes at the item's indentation
        (
            "# A\n- step\n- ~~~sh\n  # comment\n  ~~~\n# B\nbody",
            [{"Header1": "A"}, {"Header1": "B"}],
        ),
        # A fence indented as code still hides the "#" lines after it, as before
        (
            "# A\n- Install:\n\n"
            "      ```bash\n      # comment\n      ```\n\n## B\nbody",
            [{"Header1": "A"}, {"Header1": "A", "Header2": "B"}],
        ),
        # A block quote ends the list item, so the fence after it is top level
        (
            "# A\n- item\n> quote\n  ```\n# comment\n  ```\n# B\nbody",
            [{"Header1": "A"}, {"Header1": "B"}],
        ),
        # A fence in a block quote ends with the quote, so the line after it is
        # not a lazy paragraph continuation
        (
            "# A\n- item\n  > ```\n  > literal\noutside\n"
            "  ```\n# comment\n  ```\n# B\nbody",
            [{"Header1": "A"}, {"Header1": "B"}],
        ),
        (
            "# A\n- item\n  > ~~~\n  > ```\n  > text\noutside\n"
            "  ```\n# comment\n  ```\n# B\nbody",
            [{"Header1": "A"}, {"Header1": "B"}],
        ),
        # A paragraph after the quoted fence still continues lazily, keeping the
        # list item open
        (
            "# A\n- item\n  > ```\n  > code\n  > ```\n  > text\nlazy\n"
            "  ```\n# c\n  ```\n# B\nbody",
            [{"Header1": "A"}, {"Header1": "c"}],
        ),
        # A blank line right after an empty list item ends the item
        (
            "# A\n-\n\n  ```\n# comment\n  ```\n# B\nbody",
            [{"Header1": "A"}, {"Header1": "B"}],
        ),
        # An HTML block ends the list items it isn't indented into
        (
            "# A\n- item\n<div>\n</div>\n\n  ```\n# comment\n  ```\n# B\nbody",
            [{"Header1": "A"}, {"Header1": "B"}],
        ),
        # A quoted fence ends with its list item, even if the next item is at the
        # same column
        (
            "# A\n- > ```\n- > ```\n  > text\noutside\n"
            "  ```\n# comment\n  ```\n# B\nbody",
            [{"Header1": "A"}, {"Header1": "B"}],
        ),
        # A ">" after the quoted fence's own quote markers is code
        (
            "# A\n- item\n  > ```\n  > > ```\n  > text\noutside\n"
            "  ```\n# comment\n  ```\n# B\nbody",
            [{"Header1": "A"}, {"Header1": "B"}],
        ),
        # A fence after a list marker in a block quote is tracked too
        (
            "# A\n- item\n  > - ```\n  >   code\noutside\n"
            "  ```\n# comment\n  ```\n# B\nbody",
            [{"Header1": "A"}, {"Header1": "B"}],
        ),
    ],
)
def test_md_header_text_splitter_code_fence_indentation(
    markdown_document: str, expected_metadata: list
) -> None:
    """Code fences follow the CommonMark indentation rules."""
    output = MarkdownHeaderTextSplitter().split_text(markdown_document)
    assert [chunk.metadata for chunk in output] == expected_metadata


def test_md_header_text_splitter_custom_separator_code_fence() -> None:
    """With a custom separator, fences are still read line by line."""
    markdown_document = "# A\n\n```python\nx = `y`\n\n# comment\n\n```\n\n# B\n\nbody"
    output = MarkdownHeaderTextSplitter().split_text(
        markdown_document, separator="\n\n"
    )
    assert [chunk.metadata for chunk in output] == [
        {"Header1": "A"},
        {"Header1": "B"},
    ]


@pytest.mark.parametrize(
    "line",
    [
        "`" * 300_000 + " info with a ` backtick",
        "- " * 20_000 + "item",
        "- " * 20_000 + "* * *",
        ">" * 1_000_000 + "x",
        "> - " * 20_000 + "```",
    ],
)
def test_markdown_code_lines_long_line_is_fast(line: str) -> None:
    """Fence, list and block quote detection take linear time on a long line.

    There is no time limit here: a quadratic version would take minutes on these
    lines and show up as a slow or timed-out test run.
    """
    assert _markdown_code_lines(["# A", line, "# B"]) == [False, False, False]


def test_character_text_splitter() -> None:
    """Test splitting by character count."""
    text = "foo bar baz 123"
    splitter = CharacterTextSplitter(separator=" ", chunk_size=7, chunk_overlap=3)
    output = splitter.split_text(text)
    expected_output = ["foo bar", "bar baz", "baz 123"]
    assert output == expected_output


def test_character_text_splitter_empty_doc() -> None:
    """Test splitting by character count doesn't create empty documents."""
    text = "db  gpt"
    splitter = CharacterTextSplitter(separator=" ", chunk_size=2, chunk_overlap=0)
    output = splitter.split_text(text)
    expected_output = ["db", "gpt"]
    assert output == expected_output


def test_separator_text_splitter_defaults_enable_merge() -> None:
    """The splitter can be created with only a separator, merging off by default."""
    splitter = SeparatorTextSplitter(separator="|")
    assert splitter.split_text("a|b|c") == ["a", "b", "c"]
    # ChunkStrategy.match passes enable_merge=None when it is left unset
    assert SeparatorTextSplitter(separator="|", enable_merge=None).split_text(
        "a|b||c"
    ) == ["a", "b", "c"]


def test_separator_text_splitter_enable_merge() -> None:
    """An explicit enable_merge=True still merges the splits."""
    splitter = SeparatorTextSplitter(
        separator="|", enable_merge=True, chunk_size=5, chunk_overlap=0
    )
    assert splitter.split_text("ab|cd|ef|gh") == ["ab|cd", "ef|gh"]
