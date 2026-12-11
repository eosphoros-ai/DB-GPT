"""Text splitter module for splitting text into chunks."""

import bisect
import copy
import logging
import re
from abc import ABC, abstractmethod
from typing import (
    Any,
    Callable,
    Dict,
    Iterable,
    List,
    Optional,
    Tuple,
    TypedDict,
    Union,
    cast,
)

from dbgpt.core import Chunk, Document
from dbgpt.core.awel.flow import Parameter, ResourceCategory, register_resource
from dbgpt.util.i18n_utils import _

logger = logging.getLogger(__name__)


class TextSplitter(ABC):
    """Interface for splitting text into chunks.

    Refer to `Langchain Text Splitter <https://github.com/langchain-ai/langchain/blob/
    master/libs/langchain/langchain/text_splitter.py>`_
    """

    outgoing_edges = 1

    def __init__(
        self,
        chunk_size: int = 4000,
        chunk_overlap: int = 200,
        length_function: Callable[[str], int] = len,
        filters=None,
        separator: str = "",
    ):
        """Create a new TextSplitter."""
        if filters is None:
            filters = []
        if chunk_overlap > chunk_size:
            raise ValueError(
                f"Got a larger chunk overlap ({chunk_overlap}) than chunk size "
                f"({chunk_size}), should be smaller."
            )
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap
        self._length_function = length_function
        self._filter = filters
        self._separator = separator

    @abstractmethod
    def split_text(self, text: str, **kwargs) -> List[str]:
        """Split text into multiple components."""

    def create_documents(
        self,
        texts: List[str],
        metadatas: Optional[List[dict]] = None,
        separator: Optional[str] = None,
        **kwargs,
    ) -> List[Chunk]:
        """Create documents from a list of texts."""
        _metadatas = metadatas or [{}] * len(texts)
        chunks = []
        for i, text in enumerate(texts):
            if _metadatas[i].get("type") == "excel":
                table_chunk = Chunk(content=text, metadata=copy.deepcopy(_metadatas[i]))
                chunks.append(table_chunk)
            else:
                for chunk in self.split_text(text, separator=separator, **kwargs):
                    new_doc = Chunk(
                        content=chunk, metadata=copy.deepcopy(_metadatas[i])
                    )
                    chunks.append(new_doc)
        return chunks

    def split_documents(self, documents: Iterable[Document], **kwargs) -> List[Chunk]:
        """Split documents."""
        texts = []
        metadatas = []
        for doc in documents:
            # Iterable just supports one iteration
            texts.append(doc.content)
            metadatas.append(doc.metadata)
        return self.create_documents(texts, metadatas, **kwargs)

    def _join_docs(self, docs: List[str], separator: str, **kwargs) -> Optional[str]:
        text = separator.join(docs)
        text = text.strip()
        if text == "":
            return None
        else:
            return text

    def _merge_splits(
        self,
        splits: Iterable[str | dict],
        separator: Optional[str] = None,
        chunk_size: Optional[int] = None,
        chunk_overlap: Optional[int] = None,
    ) -> List[str]:
        # We now want to combine these smaller pieces into medium size
        # chunks to send to the LLM.
        if chunk_size is None:
            chunk_size = self._chunk_size
        if chunk_overlap is None:
            chunk_overlap = self._chunk_overlap
        if separator is None:
            separator = self._separator
        separator_len = self._length_function(separator)

        docs = []
        current_doc: List[str] = []
        total = 0
        for s in splits:
            d = cast(str, s)
            _len = self._length_function(d)
            if (
                total + _len + (separator_len if len(current_doc) > 0 else 0)
                > chunk_size
            ):
                if total > chunk_size:
                    logger.warning(
                        f"Created a chunk of size {total}, "
                        f"which is longer than the specified {chunk_size}"
                    )
                if len(current_doc) > 0:
                    doc = self._join_docs(current_doc, separator)
                    if doc is not None:
                        docs.append(doc)
                    # Keep on popping if:
                    # - we have a larger chunk than in the chunk overlap
                    # - or if we still have any chunks and the length is long
                    while total > chunk_overlap or (
                        total + _len + (separator_len if len(current_doc) > 0 else 0)
                        > chunk_size
                        and total > 0
                    ):
                        total -= self._length_function(current_doc[0]) + (
                            separator_len if len(current_doc) > 1 else 0
                        )
                        current_doc = current_doc[1:]
            current_doc.append(d)
            total += _len + (separator_len if len(current_doc) > 1 else 0)
        doc = self._join_docs(current_doc, separator)
        if doc is not None:
            docs.append(doc)
        return docs

    def clean(self, documents: List[dict], filters: List[str]):
        """Clean the documents."""
        for special_character in filters:
            for doc in documents:
                doc["content"] = doc["content"].replace(special_character, "")
        return documents

    def run(  # type: ignore
        self,
        documents: Union[dict, List[dict]],
        meta: Optional[Union[Dict[str, str], List[Dict[str, str]]]] = None,
        separator: Optional[str] = None,
        chunk_size: Optional[int] = None,
        chunk_overlap: Optional[int] = None,
        filters: Optional[List[str]] = None,
    ):
        """Run the text splitter."""
        if separator is None:
            separator = self._separator
        if chunk_size is None:
            chunk_size = self._chunk_size
        if chunk_overlap is None:
            chunk_overlap = self._chunk_overlap
        if filters is None:
            filters = self._filter
        ret = []
        if type(documents) is dict:  # single document
            text_splits = self.split_text(
                documents["content"],
                separator=separator,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
            )
            for i, txt in enumerate(text_splits):
                doc = copy.deepcopy(documents)
                doc["content"] = txt

                if "meta" not in doc.keys() or doc["meta"] is None:
                    doc["meta"] = {}

                doc["meta"]["_split_id"] = i
                ret.append(doc)

        elif type(documents) is list:  # list document
            for document in documents:
                text_splits = self.split_text(
                    document["content"],
                    separator=separator,
                    chunk_size=chunk_size,
                    chunk_overlap=chunk_overlap,
                )
                for i, txt in enumerate(text_splits):
                    doc = copy.deepcopy(document)
                    doc["content"] = txt

                    if "meta" not in doc.keys() or doc["meta"] is None:
                        doc["meta"] = {}

                    doc["meta"]["_split_id"] = i
                    ret.append(doc)
        if filters is not None and len(filters) > 0:
            ret = self.clean(ret, filters)
        result = {"documents": ret}
        return result, "output_1"


@register_resource(
    _("Character Text Splitter"),
    "character_text_splitter",
    category=ResourceCategory.RAG,
    parameters=[
        Parameter.build_from(
            _("Separator"),
            "separator",
            str,
            description=_("Separator to split the text."),
            optional=True,
            default="\n\n",
        ),
    ],
    description="Split text by characters.",
)
class CharacterTextSplitter(TextSplitter):
    """Implementation of splitting text that looks at characters.

    Refer to `Langchain Test Splitter <https://github.com/langchain-ai/langchain/blob/
    master/libs/langchain/langchain/text_splitter.py>`_
    """

    def __init__(self, separator: str = "\n\n", filters=None, **kwargs: Any):
        """Create a new TextSplitter."""
        super().__init__(**kwargs)
        if filters is None:
            filters = []
        self._separator = separator
        self._filter = filters

    def split_text(
        self, text: str, separator: Optional[str] = None, **kwargs
    ) -> List[str]:
        """Split incoming text and return chunks."""
        # First we naively split the large input into a bunch of smaller ones.
        if separator is None:
            separator = self._separator
        if separator:
            splits = text.split(separator)
        else:
            splits = list(text)
        return self._merge_splits(splits, separator, **kwargs)


@register_resource(
    _("Recursive Character Text Splitter"),
    "recursive_character_text_splitter",
    category=ResourceCategory.RAG,
    parameters=[
        # TODO: Support list of separators
        # Parameter.build_from(
        #     "Separators",
        #     "separators",
        #     List[str],
        #     description="List of separators to split the text.",
        #     optional=True,
        #     default=["###", "\n", " ", ""],
        # ),
    ],
    description=_("Split text by characters recursively."),
)
class RecursiveCharacterTextSplitter(TextSplitter):
    """Implementation of splitting text that looks at characters.

    Recursively tries to split by different characters to find one
    that works.

    Refer to `Langchain Test Splitter <https://github.com/langchain-ai/langchain/blob/
    master/libs/langchain/langchain/text_splitter.py>`_
    """

    def __init__(self, separators: Optional[List[str]] = None, **kwargs: Any):
        """Create a new TextSplitter."""
        super().__init__(**kwargs)
        self._separators = separators or ["###", "\n", " ", ""]

    def split_text(
        self, text: str, separator: Optional[str] = None, **kwargs
    ) -> List[str]:
        """Split incoming text and return chunks."""
        final_chunks = []
        # Get appropriate separator to use
        separator = self._separators[-1]
        for _s in self._separators:
            if _s == "":
                separator = _s
                break
            if _s in text:
                separator = _s
                break
        # Now that we have the separator, split the text
        if separator:
            splits = text.split(separator)
        else:
            splits = list(text)
        # Now go merging things, recursively splitting longer texts.
        _good_splits = []
        for s in splits:
            if self._length_function(s) < self._chunk_size:
                _good_splits.append(s)
            else:
                if _good_splits:
                    merged_text = self._merge_splits(
                        _good_splits,
                        separator,
                        chunk_size=kwargs.get("chunk_size", None),
                        chunk_overlap=kwargs.get("chunk_overlap", None),
                    )
                    final_chunks.extend(merged_text)
                    _good_splits = []
                other_info = self.split_text(s)
                final_chunks.extend(other_info)
        if _good_splits:
            merged_text = self._merge_splits(
                _good_splits,
                separator,
                chunk_size=kwargs.get("chunk_size", None),
                chunk_overlap=kwargs.get("chunk_overlap", None),
            )
            final_chunks.extend(merged_text)
        return final_chunks


@register_resource(
    _("Spacy Text Splitter"),
    "spacy_text_splitter",
    category=ResourceCategory.RAG,
    parameters=[
        Parameter.build_from(
            _("Pipeline"),
            "pipeline",
            str,
            description=_("Spacy pipeline to use for tokenization."),
            optional=True,
            default="zh_core_web_sm",
        ),
    ],
    description=_("Split text by sentences using Spacy."),
)
class SpacyTextSplitter(TextSplitter):
    """Implementation of splitting text that looks at sentences using Spacy.

    Refer to `Langchain Test Splitter <https://github.com/langchain-ai/langchain/blob/
    master/libs/langchain/langchain/text_splitter.py>`_
    """

    def __init__(self, pipeline: str = "zh_core_web_sm", **kwargs: Any) -> None:
        """Initialize the spacy text splitter."""
        super().__init__(**kwargs)
        try:
            import spacy
        except ImportError:
            raise ImportError(
                "Spacy is not installed, please install it with `pip install spacy`."
            )
        try:
            self._tokenizer = spacy.load(pipeline)
        except Exception:
            spacy.cli.download(pipeline)
            self._tokenizer = spacy.load(pipeline)

    def split_text(
        self, text: str, separator: Optional[str] = None, **kwargs
    ) -> List[str]:
        """Split incoming text and return chunks."""
        if len(text) > 1000000:
            self._tokenizer.max_length = len(text) + 100
        splits = (str(s) for s in self._tokenizer(text).sents)
        return self._merge_splits(splits, separator, **kwargs)


class HeaderType(TypedDict):
    """Header type as typed dict."""

    level: int
    name: str
    data: str


class LineType(TypedDict):
    """Line type as typed dict."""

    metadata: Dict[str, str]
    content: str


# Patterns for the CommonMark block starts that decide where code blocks are
_LIST_MARKER_RE = re.compile(r"([-+*]|\d{1,9}[.)])( *)")
_THEMATIC_BREAK_RE = re.compile(r"([-*_])( *\1){2,} *$")
_ATX_HEADING_RE = re.compile(r"#{1,6}( |$)")
_CODE_FENCE_RE = re.compile(r"`{3,}|~{3,}")
# HTML blocks of types 1 to 6, the ones that can interrupt a paragraph
_HTML_BLOCK_START_RE = re.compile(
    r"<(?:script|pre|style|textarea)(?:\s|>|$)|<!--|<\?|<![A-Za-z]|<!\[CDATA\[|"
    r"</?(?:address|article|aside|base|basefont|blockquote|body|caption|center|col"
    r"|colgroup|dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer"
    r"|form|frame|frameset|h[1-6]|head|header|hr|html|iframe|legend|li|link|main"
    r"|menu|menuitem|nav|noframes|ol|optgroup|option|p|param|search|section"
    r"|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul)(?:\s|/?>|$)",
    re.IGNORECASE,
)


def _match_code_fence(text: str) -> Optional[str]:
    """Return the code fence that opens on this text, if any."""
    fence_match = _CODE_FENCE_RE.match(text)
    if not fence_match:
        return None
    fence = fence_match.group()
    # A backtick fence's info string can't contain a backtick, so a line like
    # "```` ``` ````" is inline code, not a fence
    if fence[0] == "`" and "`" in text[len(fence) :]:
        return None
    return fence


def _quote_content(text: str) -> Optional[str]:
    """Return a block quote line without its ">" markers.

    Returns None if the content is indented code.
    """
    pos = 0
    while pos < len(text) and text[pos] == ">":
        pos += 1
        start = pos
        while pos < len(text) and text[pos] == " ":
            pos += 1
        if pos - start >= 5:
            return None
    return text[pos:]


def _quoted_fence(text: str) -> Optional[Tuple[str, int, Tuple[int, ...]]]:
    """Return the code fence that opens on a block quote line, if any.

    The fence can follow more ">" markers and list markers. Returns its
    character and length, and its containers from the outside in: -1 for a
    block quote, and the content column of a list item relative to the content
    of the container around it.
    """
    containers: List[int] = []
    pos = start = 0
    while True:
        end = pos
        while end < len(text) and text[end] == " ":
            end += 1
        if end - start >= 4:
            # Indented code
            return None
        if text.startswith(">", end):
            containers.append(-1)
            pos = start = end + (2 if text.startswith("> ", end) else 1)
            continue
        marker = _LIST_MARKER_RE.match(text, end)
        if not marker or not marker.group(2):
            break
        spaces = len(marker.group(2))
        column = marker.start(2) + (1 if spaces > 4 else spaces)
        containers.append(column - start)
        pos, start = marker.end(), column
    code_fence = _match_code_fence(text[end:])
    if not code_fence:
        return None
    return code_fence[0], len(code_fence), tuple(containers)


def _quoted_fence_content(text: str, containers: Tuple[int, ...]) -> Optional[int]:
    """Return where a quoted fence's content starts on this line.

    Returns None if the line isn't in all of the fence's containers, as
    returned by ``_quoted_fence``.
    """
    pos = 0
    for container in containers:
        end = pos
        if container < 0:
            # A ">" marker, with up to three spaces before it
            while end < len(text) and end - pos < 3 and text[end] == " ":
                end += 1
            if not text.startswith(">", end):
                return None
            pos = end + (2 if text.startswith("> ", end) else 1)
        elif pos >= len(text):
            # A blank line stays in a list item
            return pos
        else:
            while end < len(text) and end - pos < container and text[end] == " ":
                end += 1
            if end - pos < container:
                return None
            pos = end
    return pos


def _strip_list_marker(text: str) -> str:
    """Remove a list marker at the start of the text, if any."""
    marker = _LIST_MARKER_RE.match(text)
    if marker and (marker.group(2) or marker.end() == len(text)):
        return text[marker.end() :]
    return text


def _is_quote_paragraph(text: str) -> bool:
    """Whether a block quote line holds paragraph text, which can continue."""
    content = _quote_content(text)
    if content is None:
        return False
    text = _strip_list_marker(content)
    return bool(text) and not (
        _match_code_fence(text)
        or _ATX_HEADING_RE.match(text)
        or _THEMATIC_BREAK_RE.match(text)
    )


def _markdown_code_lines(lines: List[str]) -> List[bool]:
    """Mark the lines that are in a code block, where "#" is not a header.

    Follows the CommonMark rules: a fence is indented at most three spaces
    relative to its list item (if any), a backtick fence has no backtick in its
    info string, and a block closes on a fence of the same character, at least as
    long, with nothing after it. A fence indented four or more spaces is part of
    an indented block, which is code from that fence until the block ends.
    """
    in_code: List[bool] = []
    # Content columns of the open list items, outermost first
    list_items: List[int] = []
    # Character, length and list item column of the open code fence
    fence: Optional[Tuple[str, int, int]] = None
    in_paragraph = False
    # The paragraph is in a block quote, where any list item ends it
    quote_paragraph = False
    # In an indented block, after a fence
    indented_fence = False
    # Character, length, list item column and containers (see _quoted_fence)
    # of a code fence in a block quote, which ends with the quote
    quote_fence: Optional[Tuple[str, int, int, Tuple[int, ...]]] = None
    # The previous line was an empty list item, which a blank line closes
    empty_item = False
    for raw_line in lines:
        line = raw_line.expandtabs(4).rstrip()
        indent = len(line) - len(line.lstrip(" "))
        if not line:
            in_code.append(fence is not None or indented_fence)
            in_paragraph = False
            quote_fence = None
            if empty_item:
                list_items.pop()
                empty_item = False
            continue
        empty_item = False
        if fence:
            char, length, column = fence
            if indent >= column:
                rest = line[indent:]
                if (
                    indent - column < 4
                    and len(rest) >= length
                    and rest == char * len(rest)
                ):
                    fence = None
                in_code.append(True)
                continue
            # A line left of the list item ends the item and its code block
            fence = None

        # List items this line is indented enough to stay in (their content
        # columns increase with nesting)
        kept = bisect.bisect_right(list_items, indent)
        base = list_items[kept - 1] if kept else 0
        pos = indent
        new_items: List[int] = []
        # A thematic break can only start where the rest of the line is one of
        # "-", "*" or "_" and spaces
        last = line[-1]
        thematic_start = len(line.rstrip(" " + last)) if last in "-*_" else len(line)
        while pos - base < 4 and not (
            pos >= thematic_start and _THEMATIC_BREAK_RE.match(line, pos)
        ):
            marker = _LIST_MARKER_RE.match(line, pos)
            if not marker or (marker.end() < len(line) and not marker.group(2)):
                break
            empty = marker.end() == len(line)
            # An empty item or an ordered list not starting at 1 can't
            # interrupt a paragraph in the same list item
            if (
                in_paragraph
                and not quote_paragraph
                and kept == len(list_items)
                and not new_items
                and (empty or marker.group(1)[:-1] not in ("", "1"))
            ):
                break
            spaces = len(marker.group(2))
            base = marker.start(2) + (1 if empty or spaces > 4 else spaces)
            new_items.append(base)
            pos = marker.end()
            if empty:
                break
        rest = line[pos:]
        rel_indent = pos - base
        indented_fence = rel_indent >= 4 and (
            indented_fence or rest.startswith(("```", "~~~"))
        )

        # A paragraph ends on a block start indented less than four spaces
        # relative to the paragraph's own list item
        paragraph_indent = pos - (list_items[-1] if list_items else 0)
        if in_paragraph and not new_items:
            if paragraph_indent >= 4 or not (
                _match_code_fence(rest)
                or _ATX_HEADING_RE.match(rest)
                or _THEMATIC_BREAK_RE.match(rest)
                or _HTML_BLOCK_START_RE.match(rest)
                or rest.startswith(">")
            ):
                # Paragraph continuation, which keeps its list items open
                in_code.append(indented_fence)
                continue
        del list_items[kept:]
        list_items.extend(new_items)
        quote_paragraph = False
        # A line without ">" ends the block quote and its code fence
        open_quote_fence, quote_fence = quote_fence, None
        if not rest or rel_indent >= 4:
            # Empty list item, or indented code, which can't open a fence
            in_code.append(indented_fence)
            in_paragraph = False
            empty_item = not rest
        elif code_fence := _match_code_fence(rest):
            fence = (code_fence[0], len(code_fence), base)
            in_code.append(True)
            in_paragraph = False
        elif rest.startswith(">"):
            # A block quote, which ends the list items it isn't indented into.
            # Its own lines start with ">", so they are never headers here, but
            # a paragraph in it can continue on the next lines. A code fence in
            # the quote is tracked so its lines aren't read as paragraph text.
            in_code.append(False)
            in_fence = False
            # The fence continues on the lines that stay in its block quotes and
            # list items. Only their markers and indentation are removed, so a
            # ">" after them is code. A new list item ends the fence.
            if open_quote_fence and open_quote_fence[2] == base and not new_items:
                char, length, _, containers = open_quote_fence
                start = _quoted_fence_content(rest, containers)
                if start is not None:
                    in_fence = True
                    closer = rest[start:]
                    stripped = closer.lstrip(" ")
                    if not (
                        len(closer) - len(stripped) < 4
                        and len(stripped) >= length
                        and stripped == char * len(stripped)
                    ):
                        quote_fence = open_quote_fence
            if in_fence:
                in_paragraph = False
            elif quoted := _quoted_fence(rest):
                quote_fence = (quoted[0], quoted[1], base, quoted[2])
                in_paragraph = False
            else:
                in_paragraph = quote_paragraph = _is_quote_paragraph(rest)
        else:
            in_code.append(False)
            in_paragraph = not (
                _ATX_HEADING_RE.match(rest) or _THEMATIC_BREAK_RE.match(rest)
            )
    return in_code


@register_resource(
    _("Markdown Header Text Splitter"),
    "markdown_header_text_splitter",
    category=ResourceCategory.RAG,
    parameters=[
        Parameter.build_from(
            _("Return Each Line"),
            "return_each_line",
            bool,
            description=_("Return each line with associated headers."),
            optional=True,
            default=False,
        ),
        Parameter.build_from(
            _("Chunk Size"),
            "chunk_size",
            int,
            description=_("Size of each chunk."),
            optional=True,
            default=4000,
        ),
        Parameter.build_from(
            _("Chunk Overlap"),
            "chunk_overlap",
            int,
            description=_("Overlap between chunks."),
            optional=True,
            default=200,
        ),
        Parameter.build_from(
            _("Separator"),
            "separator",
            str,
            description=_("Separator to split the text."),
            optional=True,
            default="\n",
        ),
    ],
    description=_("Split markdown text by headers."),
)
class MarkdownHeaderTextSplitter(TextSplitter):
    """Implementation of splitting markdown files based on specified headers.

    Refer to `Langchain Text Splitter <https://github.com/langchain-ai/langchain/blob/
    master/libs/langchain/langchain/text_splitter.py>`_
    """

    outgoing_edges = 1

    def __init__(
        self,
        headers_to_split_on=None,
        return_each_line: bool = False,
        filters=None,
        chunk_size: int = 4000,
        chunk_overlap: int = 200,
        length_function: Callable[[str], int] = len,
        separator="\n",
    ):
        """Create a new MarkdownHeaderTextSplitter.

        Args:
            headers_to_split_on: Headers we want to track
            return_each_line: Return each line w/ associated headers
        """
        # Output line-by-line or aggregated into chunks w/ common headers
        if headers_to_split_on is None:
            headers_to_split_on = [
                ("#", "Header1"),
                ("##", "Header2"),
                ("###", "Header3"),
                ("####", "Header4"),
                ("#####", "Header5"),
                ("######", "Header6"),
            ]
        if filters is None:
            filters = []
        self.return_each_line = return_each_line
        self._chunk_size = chunk_size
        # Given the headers we want to split on,
        # (e.g., "#, ##, etc") order by length
        self.headers_to_split_on = sorted(
            headers_to_split_on, key=lambda split: len(split[0]), reverse=True
        )
        self._filter = filters
        self._length_function = length_function
        self._separator = separator
        self._chunk_overlap = chunk_overlap

    def create_documents(
        self,
        texts: List[str],
        metadatas: Optional[List[dict]] = None,
        separator: Optional[str] = None,
        **kwargs,
    ) -> List[Chunk]:
        """Create documents from a list of texts."""
        _metadatas = metadatas or [{}] * len(texts)
        chunks = []
        for i, text in enumerate(texts):
            if _metadatas[i].get("type") == "excel":
                table_chunk = Chunk(content=text, metadata=copy.deepcopy(_metadatas[i]))
                chunks.append(table_chunk)
            else:
                for chunk in self.split_text(text, separator, **kwargs):
                    metadata = chunk.metadata or {}
                    metadata.update(_metadatas[i])
                    new_doc = Chunk(content=chunk.content, metadata=metadata)
                    chunks.append(new_doc)
        return chunks

    def aggregate_lines_to_chunks(self, lines: List[LineType]) -> List[Chunk]:
        """Aggregate lines into chunks based on common metadata.

        Args:
            lines: Line of text / associated header metadata
        """
        aggregated_chunks: List[LineType] = []

        for line in lines:
            if (
                aggregated_chunks
                and aggregated_chunks[-1]["metadata"] == line["metadata"]
            ):
                # If the last line in the aggregated list
                # has the same metadata as the current line,
                # append the current content to the last lines's content
                aggregated_chunks[-1]["content"] += "  \n" + line["content"]
            else:
                # Otherwise, append the current line to the aggregated list
                subtitles = "-".join((list(line["metadata"].values())))
                line["content"] = f'"{subtitles}": ' + line["content"]
                aggregated_chunks.append(line)

        chunks = []
        fallback_splitter = RecursiveCharacterTextSplitter(
            chunk_size=self._chunk_size,
            chunk_overlap=self._chunk_overlap,
            length_function=self._length_function,
        )
        for chunk in aggregated_chunks:
            content = chunk["content"]
            metadata = chunk["metadata"]
            if self._length_function(content) <= self._chunk_size:
                chunks.append(Chunk(content=content, metadata=copy.deepcopy(metadata)))
                continue
            for split_content in fallback_splitter.split_text(content):
                chunks.append(
                    Chunk(content=split_content, metadata=copy.deepcopy(metadata))
                )
        return chunks

    def split_text(  # type: ignore
        self,
        text: str,
        separator: Optional[str] = None,
        chunk_size: Optional[int] = None,
        chunk_overlap: Optional[int] = None,
        **kwargs,
    ) -> List[Chunk]:
        """Split incoming text and return chunks.

        Args:
            text(str): The input text
            separator(str): The separator to use for splitting the text
            chunk_size(int): The size of each chunk
            chunk_overlap(int): The overlap between chunks
        """
        if separator is None:
            separator = self._separator
        if chunk_size is None:
            chunk_size = self._chunk_size
        if chunk_overlap is None:
            chunk_overlap = self._chunk_overlap

        # Split the input text by newline character ("\n").
        lines = text.split(separator)
        # Final output
        lines_with_metadata: List[LineType] = []
        # Content and metadata of the chunk currently being processed
        current_content: List[str] = []
        current_metadata: Dict[str, str] = {}
        # Keep track of the nested header structure
        # header_stack: List[Dict[str, Union[int, str]]] = []
        header_stack: List[HeaderType] = []
        initial_metadata: Dict[str, str] = {}
        # Determine whether a line is within a markdown code block.
        code_lines: List[bool]
        if separator == "\n":
            code_lines = _markdown_code_lines(lines)
        else:
            # An element can hold several lines: use the line where its text
            # starts, since that is where a header would be
            physical_lines = text.split("\n")
            physical_code = _markdown_code_lines(physical_lines)
            line_starts: List[int] = []
            offset = 0
            for physical_line in physical_lines:
                line_starts.append(offset)
                offset += len(physical_line) + 1
            code_lines = []
            offset = 0
            for line in lines:
                first = offset + len(line) - len(line.lstrip())
                code_lines.append(
                    physical_code[bisect.bisect_right(line_starts, first) - 1]
                )
                offset += len(line) + len(separator)
        for line, in_code_block in zip(lines, code_lines):
            stripped_line = line.strip()
            # Check each line against each of the header types (e.g., #, ##)
            for sep, name in self.headers_to_split_on:
                # Check if line starts with a header that we intend to split on
                if (
                    (not in_code_block)
                    and stripped_line.startswith(sep)
                    and (
                        # Header with no text OR header is followed by space
                        # Both are valid conditions that sep is being used a header
                        len(stripped_line) == len(sep) or stripped_line[len(sep)] == " "
                    )
                ):
                    # Ensure we are tracking the header as metadata
                    if name is not None:
                        # Get the current header level
                        current_header_level = sep.count("#")

                        # Pop out headers of lower or same level from the stack
                        while (
                            header_stack
                            and header_stack[-1]["level"] >= current_header_level
                        ):
                            # We have encountered a new header
                            # at the same or higher level
                            popped_header = header_stack.pop()
                            # Clear the metadata for the
                            # popped header in initial_metadata
                            if popped_header["name"] in initial_metadata:
                                initial_metadata.pop(popped_header["name"])

                        # Push the current header to the stack
                        header: HeaderType = {
                            "level": current_header_level,
                            "name": name,
                            "data": stripped_line[len(sep) :].strip(),
                        }
                        header_stack.append(header)
                        # Update initial_metadata with the current header
                        initial_metadata[name] = header["data"]

                    # Add the previous line to the lines_with_metadata
                    # only if current_content is not empty
                    if current_content:
                        lines_with_metadata.append(
                            {
                                "content": separator.join(current_content),
                                "metadata": current_metadata.copy(),
                            }
                        )
                        current_content.clear()

                    break
            else:
                if stripped_line:
                    current_content.append(stripped_line)
                elif current_content:
                    lines_with_metadata.append(
                        {
                            "content": separator.join(current_content),
                            "metadata": current_metadata.copy(),
                        }
                    )
                    current_content.clear()

            current_metadata = initial_metadata.copy()
        if current_content:
            lines_with_metadata.append(
                {
                    "content": separator.join(current_content),
                    "metadata": current_metadata,
                }
            )
        # lines_with_metadata has each line with associated header metadata
        # aggregate these into chunks based on common metadata
        if not self.return_each_line:
            return self.aggregate_lines_to_chunks(lines_with_metadata)
        else:
            return [
                Document(content=chunk["content"], metadata=chunk["metadata"])
                for chunk in lines_with_metadata
            ]

    def clean(self, documents: List[dict], filters: Optional[List[str]] = None):
        """Clean the documents."""
        if filters is None:
            filters = self._filter
        for special_character in filters:
            for doc in documents:
                doc["content"] = doc["content"].replace(special_character, "")
        return documents

    def _join_docs(self, docs: List[str], separator: str, **kwargs) -> Optional[str]:
        text = separator.join(docs)
        text = text.strip()
        if text == "":
            return None
        else:
            return text

    def _merge_splits(
        self,
        documents: Iterable[str | dict],
        separator: Optional[str] = None,
        chunk_size: Optional[int] = None,
        chunk_overlap: Optional[int] = None,
    ) -> List[str]:
        # We now want to combine these smaller pieces into medium size
        # chunks to send to the LLM.
        if chunk_size is None:
            chunk_size = self._chunk_size
        if chunk_overlap is None:
            chunk_overlap = self._chunk_overlap
        if separator is None:
            separator = self._separator
        separator_len = self._length_function(separator)

        docs = []
        current_doc: List[str] = []
        total = 0
        for _doc in documents:
            dict_doc = cast(dict, _doc)
            if dict_doc["metadata"] != {}:
                head = sorted(
                    dict_doc["metadata"].items(), key=lambda x: x[0], reverse=True
                )[0][1]
                d = head + separator + dict_doc["page_content"]
            else:
                d = dict_doc["page_content"]
            _len = self._length_function(d)
            if (
                total + _len + (separator_len if len(current_doc) > 0 else 0)
                > chunk_size
            ):
                if total > chunk_size:
                    logger.warning(
                        f"Created a chunk of size {total}, "
                        f"which is longer than the specified {chunk_size}"
                    )
                if len(current_doc) > 0:
                    doc = self._join_docs(current_doc, separator)
                    if doc is not None:
                        docs.append(doc)
                    # Keep on popping if:
                    # - we have a larger chunk than in the chunk overlap
                    # - or if we still have any chunks and the length is long
                    while total > chunk_overlap or (
                        total + _len + (separator_len if len(current_doc) > 0 else 0)
                        > chunk_size
                        and total > 0
                    ):
                        total -= self._length_function(current_doc[0]) + (
                            separator_len if len(current_doc) > 1 else 0
                        )
                        current_doc = current_doc[1:]
            current_doc.append(d)
            total += _len + (separator_len if len(current_doc) > 1 else 0)
        doc = self._join_docs(current_doc, separator)
        if doc is not None:
            docs.append(doc)
        return docs

    def run(
        self,
        documents: Union[dict, List[dict]],
        meta: Optional[Union[Dict[str, str], List[Dict[str, str]]]] = None,
        separator: Optional[str] = None,
        chunk_size: Optional[int] = None,
        chunk_overlap: Optional[int] = None,
        filters: Optional[List[str]] = None,
    ):
        """Run the text splitter."""
        if filters is None:
            filters = self._filter
        if chunk_size is None:
            chunk_size = self._chunk_size
        if chunk_overlap is None:
            chunk_overlap = self._chunk_overlap
        if separator is None:
            separator = self._separator
        ret = []
        if type(documents) is list:
            for document in documents:
                text_splits = self.split_text(
                    document["content"], separator, chunk_size, chunk_overlap
                )
                for i, txt in enumerate(text_splits):
                    doc = {"content": txt}

                    if "meta" not in doc.keys() or doc["meta"] is None:
                        doc["meta"] = {}  # type: ignore

                    doc["meta"]["_split_id"] = i
                    ret.append(doc)
        elif type(documents) is dict:
            text_splits = self.split_text(
                documents["content"], separator, chunk_size, chunk_overlap
            )
            for i, txt in enumerate(text_splits):
                doc = {"content": txt}

                if "meta" not in doc.keys() or doc["meta"] is None:
                    doc["meta"] = {}  # type: ignore

                doc["meta"]["_split_id"] = i
                ret.append(doc)
        if filters is None:
            filters = self._filter
        if filters is not None and len(filters) > 0:
            ret = self.clean(ret, filters)
        result = {"documents": ret}
        return result, "output_1"


class ParagraphTextSplitter(CharacterTextSplitter):
    """Implementation of splitting text that looks at paragraphs."""

    def __init__(
        self,
        separator="\n",
        chunk_size: int = 0,
        chunk_overlap: int = 0,
    ):
        """Create a new ParagraphTextSplitter."""
        self._separator = separator
        if self._separator is None:
            self._separator = "\n"
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap
        self._is_paragraph = chunk_overlap

    def split_text(
        self, text: str, separator: Optional[str] = "\n", **kwargs
    ) -> List[str]:
        """Split incoming text and return chunks."""
        paragraphs = text.strip().split(self._separator)
        paragraphs = [p.strip() for p in paragraphs if p.strip() != ""]
        return paragraphs


@register_resource(
    _("Separator Text Splitter"),
    "separator_text_splitter",
    category=ResourceCategory.RAG,
    parameters=[
        Parameter.build_from(
            _("Separator"),
            "separator",
            str,
            description=_("Separator to split the text."),
            optional=True,
            default="\\n",
        ),
    ],
    description=_("Split text by separator."),
)
class SeparatorTextSplitter(CharacterTextSplitter):
    """The SeparatorTextSplitter class."""

    def __init__(self, separator: str = "\n", filters=None, **kwargs: Any):
        """Create a new TextSplitter."""
        if filters is None:
            filters = []
        self._merge = kwargs.pop("enable_merge", None) or False
        super().__init__(**kwargs)
        self._separator = separator
        self._filter = filters

    def split_text(
        self, text: str, separator: Optional[str] = None, **kwargs
    ) -> List[str]:
        """Split incoming text and return chunks."""
        if separator is None:
            separator = self._separator
        if separator:
            splits = text.split(separator)
        else:
            splits = list(text)
        if self._merge:
            return self._merge_splits(splits, separator, chunk_overlap=0, **kwargs)
        return list(filter(None, text.split(separator)))


@register_resource(
    _("Page Text Splitter"),
    "page_text_splitter",
    category=ResourceCategory.RAG,
    parameters=[
        Parameter.build_from(
            _("Separator"),
            "separator",
            str,
            description=_("Separator to split the text."),
            optional=True,
            default="\n\n",
        ),
    ],
    description=_("Split text by page."),
)
class PageTextSplitter(TextSplitter):
    """The PageTextSplitter class."""

    def __init__(self, separator: str = "\n\n", filters=None, **kwargs: Any):
        """Create a new TextSplitter."""
        super().__init__(**kwargs)
        if filters is None:
            filters = []
        self._separator = separator
        self._filter = filters

    def split_text(
        self, text: str, separator: Optional[str] = None, **kwargs
    ) -> List[str]:
        """Split incoming text and return chunks."""
        return [text]

    def create_documents(
        self,
        texts: List[str],
        metadatas: Optional[List[dict]] = None,
        separator: Optional[str] = None,
        **kwargs,
    ) -> List[Chunk]:
        """Create documents from a list of texts."""
        _metadatas = metadatas or [{}] * len(texts)
        chunks = []
        for i, text in enumerate(texts):
            new_doc = Chunk(content=text, metadata=copy.deepcopy(_metadatas[i]))
            chunks.append(new_doc)
        return chunks


class RDBTextSplitter(TextSplitter):
    """Split relational database tables and fields."""

    def __init__(self, column_separator: str = "\n", **kwargs):
        """Create a new TextSplitter."""
        self._column_separator = column_separator
        super().__init__(**kwargs)

    def split_text(self, text: str, **kwargs):
        """Split text into a couple of parts."""
        pass

    def split_documents(self, documents: Iterable[Document], **kwargs) -> List[Chunk]:
        """Split document into chunks."""
        chunks = []
        for doc in documents:
            metadata = doc.metadata
            content = doc.content
            if metadata.get("separated"):
                # separate table and field
                parts = content.split(self._separator)
                table_part, field_part = parts[0], parts[1]
                table_metadata, field_metadata = (
                    copy.deepcopy(metadata),
                    copy.deepcopy(metadata),
                )
                table_metadata["part"] = "table"  # identify of table_chunk
                field_metadata["part"] = "field"  # identify of field_chunk
                table_chunk = Chunk(content=table_part, metadata=table_metadata)
                chunks.append(table_chunk)
                field_parts = field_part.split(self._column_separator)
                for i, sub_part in enumerate(field_parts):
                    sub_metadata = copy.deepcopy(field_metadata)
                    sub_metadata["part_index"] = i
                    field_chunk = Chunk(content=sub_part, metadata=sub_metadata)
                    chunks.append(field_chunk)
            else:
                chunks.append(Chunk(content=content, metadata=metadata))
        return chunks
