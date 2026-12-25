from dbgpt.core import Chunk
from dbgpt.rag.text_splitter.text_splitter import (
    CharacterTextSplitter,
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
    SeparatorTextSplitter,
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


def test_recursive_character_text_splitter_single_character_chunks() -> None:
    splitter = RecursiveCharacterTextSplitter(chunk_size=1, chunk_overlap=0)
    assert splitter.split_text("abc") == ["a", "b", "c"]


def test_recursive_character_text_splitter_unsplittable_piece() -> None:
    splitter = RecursiveCharacterTextSplitter(
        separators=["|"], chunk_size=4, chunk_overlap=0
    )
    assert splitter.split_text("ab|unsplittable|cd") == ["ab", "unsplittable", "cd"]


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
