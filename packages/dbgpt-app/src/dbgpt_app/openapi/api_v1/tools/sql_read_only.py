"""Validate model-supplied SQL as a single read-only statement."""

import re
from typing import List, Optional, Sequence

import sqlparse
from sqlparse import tokens as T
from sqlparse.sql import Token

_MARKDOWN_ESCAPES = re.compile(r"\\([_`*])")
_EXPLAIN_PREFIX = re.compile(
    r"^EXPLAIN\s+(?:QUERY\s+PLAN\s+|ANALYZE\s+)?", re.IGNORECASE
)
_EXECUTABLE_COMMENT_PREFIXES = ("/*!", "/*m!")

_BLOCKED_FUNCTIONS = frozenset(
    {
        "benchmark",
        "dblink",
        "dblink_exec",
        "duckdb_secrets",
        "exec",
        "executable",
        "executable_pool",
        "execute",
        "export",
        "file",
        "filecluster",
        "getenv",
        "glob",
        "hdfs",
        "hdfscluster",
        "import",
        "jdbc",
        "load_extension",
        "load_file",
        "lo_export",
        "lo_import",
        "mysql",
        "odbc",
        "pg_cancel_backend",
        "pg_create_restore_point",
        "pg_logdir_ls",
        "pg_ls_dir",
        "pg_notify",
        "pg_promote",
        "pg_read_binary_file",
        "pg_read_file",
        "pg_reload_conf",
        "pg_rotate_logfile",
        "pg_sleep",
        "pg_start_backup",
        "pg_stat_file",
        "pg_stop_backup",
        "pg_switch_wal",
        "pg_terminate_backend",
        "postgresql",
        "readfile",
        "remote",
        "remotesecure",
        "s3",
        "s3cluster",
        "set_config",
        "shell",
        "sleep",
        "sqlite",
        "sys_eval",
        "sys_exec",
        "system",
        "ts_stat",
        "url",
        "urlcluster",
        "writefile",
        "xp_cmdshell",
    }
)
_BLOCKED_FUNCTION_PREFIXES = (
    "cursor_to_xml",
    "database_to_xml",
    "dblink_",
    "lo_",
    "pg_backup_",
    "pg_copy_",
    "pg_create_",
    "pg_drop_replication",
    "pg_logical_",
    "pg_ls_",
    "pg_read_",
    "pg_replication_",
    "pg_sleep",
    "pg_stat_reset",
    "postgres_",
    "query_to_xml",
    "read_",
    "schema_to_xml",
    "sqlite_",
    "table_to_xml",
)


_PG_IMPLICIT_CALL_FUNCTIONS = frozenset(
    {
        "dblink",
        "dblink_exec",
        "lo_export",
        "lo_import",
        "pg_cancel_backend",
        "pg_create_restore_point",
        "pg_logdir_ls",
        "pg_ls_dir",
        "pg_notify",
        "pg_promote",
        "pg_read_binary_file",
        "pg_read_file",
        "pg_reload_conf",
        "pg_rotate_logfile",
        "pg_sleep",
        "pg_start_backup",
        "pg_stat_file",
        "pg_stop_backup",
        "pg_switch_wal",
        "pg_terminate_backend",
        "set_config",
        "ts_stat",
    }
)
_PG_IMPLICIT_CALL_PREFIXES = (
    "cursor_to_xml",
    "database_to_xml",
    "dblink_",
    "lo_",
    "pg_backup_",
    "pg_copy_",
    "pg_create_",
    "pg_drop_replication",
    "pg_logical_",
    "pg_ls_",
    "pg_read_",
    "pg_replication_",
    "pg_sleep",
    "pg_stat_reset",
    "postgres_",
    "query_to_xml",
    "schema_to_xml",
    "table_to_xml",
)


class ReadOnlySqlError(ValueError):
    """Raised when SQL is not one read-only SELECT/WITH statement."""


def _is_blocked_function(name: str) -> bool:
    lowered = name.lower()
    return lowered in _BLOCKED_FUNCTIONS or lowered.startswith(
        _BLOCKED_FUNCTION_PREFIXES
    )


def _is_blocked_pg_implicit_call(name: str) -> bool:
    lowered = name.lower()
    return lowered in _PG_IMPLICIT_CALL_FUNCTIONS or lowered.startswith(
        _PG_IMPLICIT_CALL_PREFIXES
    )


def _strip_quotes(raw: str) -> str:
    if len(raw) >= 2:
        if raw[0] == '"' and raw[-1] == '"':
            return raw[1:-1].replace('""', '"')
        if raw[0] == "`" and raw[-1] == "`":
            return raw[1:-1].replace("``", "`")
        if raw[0] == "[" and raw[-1] == "]":
            return raw[1:-1].replace("]]", "]")
    return raw


def _decode_pg_unicode_ident(text: str, escape_char: str = "\\") -> str:
    if len(escape_char) != 1:
        return text
    escaped = re.escape(escape_char)
    pattern = re.compile(
        rf"{escaped}(?:({escaped})|\+([0-9A-Fa-f]{{6}})|([0-9A-Fa-f]{{4}}))"
    )

    def _replace(match: re.Match[str]) -> str:
        if match.group(1) is not None:
            return escape_char
        hex_digits = match.group(2) or match.group(3)
        assert hex_digits is not None
        codepoint = int(hex_digits, 16)
        return chr(codepoint) if codepoint <= 0x10FFFF else match.group(0)

    return pattern.sub(_replace, text)


def _parse_identifier_forward(
    tokens: Sequence[Token], start_idx: int
) -> tuple[Optional[str], int]:
    """Parse one SQL identifier starting at ``start_idx`` (including ``U&"..."``)."""
    n = len(tokens)
    if start_idx < 0 or start_idx >= n:
        return None, start_idx
    if (
        start_idx + 2 < n
        and tokens[start_idx].value.upper() == "U"
        and tokens[start_idx + 1].value == "&"
        and tokens[start_idx + 2].value.startswith('"')
        and tokens[start_idx + 2].value.endswith('"')
    ):
        raw_quoted = tokens[start_idx + 2].value
        next_idx = start_idx + 3
        escape_char = "\\"
        if (
            next_idx + 1 < n
            and tokens[next_idx].normalized == "UESCAPE"
            and len(tokens[next_idx + 1].value) >= 3
            and tokens[next_idx + 1].value.startswith("'")
            and tokens[next_idx + 1].value.endswith("'")
        ):
            escape_char = tokens[next_idx + 1].value[1:-1]
            next_idx += 2
        decoded = _decode_pg_unicode_ident(
            _strip_quotes(raw_quoted), escape_char=escape_char
        )
        return decoded, next_idx

    tok = tokens[start_idx]
    raw = tok.value
    if (
        tok.ttype is T.Punctuation
        or tok.ttype in T.Operator
        or tok.ttype in T.Literal.Number
        or tok.ttype is T.Wildcard
        or (raw.startswith("'") and raw.endswith("'"))
    ):
        return None, start_idx
    return _strip_quotes(raw), start_idx + 1


def _extract_identifier_before(
    tokens: Sequence[Token], open_paren_idx: int
) -> tuple[Optional[str], int]:
    """Extract the identifier ending at ``open_paren_idx - 1`` and its start index."""
    idx = open_paren_idx - 1
    if idx < 0:
        return None, idx
    escape_char = "\\"
    if (
        idx >= 2
        and tokens[idx - 1].normalized == "UESCAPE"
        and len(tokens[idx].value) >= 3
        and tokens[idx].value.startswith("'")
        and tokens[idx].value.endswith("'")
    ):
        escape_char = tokens[idx].value[1:-1]
        idx -= 2
    tok = tokens[idx]
    raw = tok.value
    if (
        idx >= 2
        and tokens[idx - 1].value == "&"
        and tokens[idx - 2].value.upper() == "U"
        and raw.startswith('"')
        and raw.endswith('"')
    ):
        decoded = _decode_pg_unicode_ident(_strip_quotes(raw), escape_char=escape_char)
        return decoded, idx - 2
    if (
        tok.ttype is T.Punctuation
        or tok.ttype in T.Operator
        or tok.ttype in T.Literal.Number
        or tok.ttype is T.Wildcard
        or (raw.startswith("'") and raw.endswith("'"))
    ):
        return None, idx
    return _strip_quotes(raw), idx


def _find_matching_paren(tokens: Sequence[Token], open_paren_idx: int) -> Optional[int]:
    depth = 0
    for j in range(open_paren_idx, len(tokens)):
        if tokens[j].ttype is T.Punctuation and tokens[j].value == "(":
            depth += 1
        elif tokens[j].ttype is T.Punctuation and tokens[j].value == ")":
            depth -= 1
            if depth == 0:
                return j
    return None


def _match_column_alias_list(
    tokens: Sequence[Token], open_paren_idx: int
) -> Optional[int]:
    """Match ``(col1, col2, ...)`` containing only 1+ plain column identifiers."""
    n = len(tokens)
    if (
        open_paren_idx >= n
        or tokens[open_paren_idx].ttype is not T.Punctuation
        or tokens[open_paren_idx].value != "("
    ):
        return None
    pos = open_paren_idx + 1
    count = 0
    while pos < n:
        ident, next_pos = _parse_identifier_forward(tokens, pos)
        if not ident:
            return None
        count += 1
        pos = next_pos
        if pos >= n or tokens[pos].ttype is not T.Punctuation:
            return None
        if tokens[pos].value == ")":
            return pos if count >= 1 else None
        if tokens[pos].value == ",":
            pos += 1
            continue
        return None
    return None


def _collect_cte_column_list_parens(tokens: Sequence[Token]) -> set[int]:
    """Return indices of ``(`` tokens that declare CTE column-alias lists."""
    exempt: set[int] = set()
    n = len(tokens)
    i = 0
    while i < n:
        can_start_with = (
            i == 0
            or (tokens[i - 1].ttype is T.Punctuation and tokens[i - 1].value == "(")
            or tokens[i - 1].normalized in {"EXPLAIN", "ANALYZE", "PLAN"}
        )
        if tokens[i].normalized == "WITH" and can_start_with:
            pos = i + 1
            if pos < n and tokens[pos].normalized == "RECURSIVE":
                pos += 1
            while pos < n:
                cte_name, pos = _parse_identifier_forward(tokens, pos)
                if not cte_name:
                    break
                col_paren: Optional[int] = None
                if (
                    pos < n
                    and tokens[pos].ttype is T.Punctuation
                    and tokens[pos].value == "("
                ):
                    close_cols = _match_column_alias_list(tokens, pos)
                    if close_cols is None:
                        break
                    col_paren = pos
                    pos = close_cols + 1
                if pos >= n or tokens[pos].normalized != "AS":
                    break
                pos += 1
                if pos < n and tokens[pos].normalized == "NOT":
                    pos += 1
                if pos < n and tokens[pos].normalized == "MATERIALIZED":
                    pos += 1
                if (
                    pos >= n
                    or tokens[pos].ttype is not T.Punctuation
                    or tokens[pos].value != "("
                ):
                    break
                if col_paren is not None:
                    exempt.add(col_paren)
                body_close = _find_matching_paren(tokens, pos)
                if body_close is None:
                    break
                pos = body_close + 1
                if (
                    pos < n
                    and tokens[pos].ttype is T.Punctuation
                    and tokens[pos].value == ","
                ):
                    pos += 1
                    continue
                break
        i += 1
    return exempt


_CLAUSE_KEYWORDS = frozenset(
    {
        "ALL",
        "AND",
        "AS",
        "BY",
        "CASE",
        "CROSS",
        "DISTINCT",
        "ELSE",
        "EXCEPT",
        "FROM",
        "FULL",
        "GROUP",
        "HAVING",
        "IN",
        "INNER",
        "INTERSECT",
        "JOIN",
        "LATERAL",
        "LEFT",
        "LIMIT",
        "NATURAL",
        "NOT",
        "OFFSET",
        "ON",
        "OR",
        "ORDER",
        "OUTER",
        "RIGHT",
        "SELECT",
        "THEN",
        "UNION",
        "USING",
        "WHEN",
        "WHERE",
        "WINDOW",
        "WITH",
    }
)


def _is_from_or_join_token(tok: Token) -> bool:
    norm = tok.normalized
    return norm == "FROM" or norm == "JOIN" or norm.endswith(" JOIN")


def _preceded_by_table_source_clause(tokens: Sequence[Token], base_idx: int) -> bool:
    """Return True when ``tokens[base_idx]`` sits at the start of a table reference."""
    # Skip optional schema.table qualification.
    while (
        base_idx >= 2
        and tokens[base_idx - 1].ttype is T.Punctuation
        and tokens[base_idx - 1].value == "."
    ):
        base_idx -= 2
    # Skip optional PostgreSQL ``ONLY`` modifier before table name.
    if base_idx >= 1 and tokens[base_idx - 1].normalized == "ONLY":
        base_idx -= 1
    if base_idx < 1:
        return False
    prev = tokens[base_idx - 1]
    if _is_from_or_join_token(prev):
        return True
    # Comma-separated table references in a FROM clause: walk back to find FROM/JOIN
    # before any clause keyword that ends the FROM clause.
    if prev.ttype is T.Punctuation and prev.value == ",":
        depth = 0
        for j in range(base_idx - 2, -1, -1):
            t = tokens[j]
            if t.ttype is T.Punctuation and t.value == ")":
                depth += 1
            elif t.ttype is T.Punctuation and t.value == "(":
                if depth == 0:
                    return False
                depth -= 1
            elif depth == 0:
                if _is_from_or_join_token(t):
                    return True
                if t.normalized in {
                    "SELECT",
                    "WHERE",
                    "GROUP",
                    "HAVING",
                    "ORDER",
                    "LIMIT",
                    "OFFSET",
                    "WINDOW",
                    "UNION",
                    "INTERSECT",
                    "EXCEPT",
                }:
                    return False
    return False


def _is_table_alias_column_list(
    tokens: Sequence[Token], alias_start_idx: int, open_paren_idx: int
) -> bool:
    """Return True for ``FROM (VALUES (1)) [AS] alias(c1, ...)`` table aliases."""
    if _match_column_alias_list(tokens, open_paren_idx) is None:
        return False
    prev_idx = alias_start_idx - 1
    if prev_idx < 0:
        return False
    # Skip optional ``WITH ORDINALITY`` before ``[AS] alias(c1, ...)``.
    if (
        prev_idx >= 2
        and tokens[prev_idx].normalized == "AS"
        and tokens[prev_idx - 1].normalized == "ORDINALITY"
        and tokens[prev_idx - 2].normalized == "WITH"
    ):
        return True
    if (
        prev_idx >= 1
        and tokens[prev_idx].normalized == "ORDINALITY"
        and tokens[prev_idx - 1].normalized == "WITH"
    ):
        return True
    prev_tok = tokens[prev_idx]
    # ``... ) alias(c1, ...)``
    if prev_tok.ttype is T.Punctuation and prev_tok.value == ")":
        return True
    # ``... ) AS alias(c1, ...)`` or ``FROM/JOIN tbl AS alias(c1, ...)``
    if prev_tok.normalized == "AS" and prev_idx >= 1:
        before_as = tokens[prev_idx - 1]
        if before_as.ttype is T.Punctuation and before_as.value == ")":
            return True
        if (
            before_as.ttype not in T.Punctuation
            and before_as.ttype not in T.Operator
            and before_as.normalized not in _CLAUSE_KEYWORDS
        ):
            return _preceded_by_table_source_clause(tokens, prev_idx - 1)
        return False
    # ``FROM/JOIN tbl alias(c1, ...)`` without AS
    if (
        prev_tok.ttype not in T.Punctuation
        and prev_tok.ttype not in T.Operator
        and prev_tok.normalized not in _CLAUSE_KEYWORDS
    ):
        return _preceded_by_table_source_clause(tokens, prev_idx)
    return False


def _is_infix_glob_operator(
    tokens: Sequence[Token], fn_name: str, fn_start_idx: int
) -> bool:
    """Return True for SQLite infix ``<expr> [NOT] GLOB (<pattern>)``."""
    if fn_name.lower() != "glob" or fn_start_idx <= 0:
        return False
    prev_idx = fn_start_idx - 1
    if tokens[prev_idx].normalized == "NOT":
        prev_idx -= 1
    if prev_idx < 0:
        return False
    prev = tokens[prev_idx]
    if prev.ttype is T.Punctuation and prev.value == ")":
        return True
    if prev.ttype in T.Literal:
        return True
    if prev.ttype in T.Keyword or _is_from_or_join_token(prev):
        return False
    return (
        prev.ttype not in T.Punctuation
        and prev.ttype not in T.Operator
        and prev.normalized not in _CLAUSE_KEYWORDS
    )


def is_executable_comment(token: Token) -> bool:
    """Return True for MySQL ``/*! ... */`` and MariaDB ``/*M! ... */`` comments."""
    return token.ttype in T.Comment.Multiline and token.value.lower().startswith(
        _EXECUTABLE_COMMENT_PREFIXES
    )


def read_only_sql(sql: str) -> str:
    """Normalize ``sql`` and reject anything that could modify the database.

    Statement type comes from a full parse (not the leading keyword), so a
    ``WITH`` prefix cannot smuggle a DELETE/UPDATE/INSERT past validation, and
    multiple statements are rejected outright.
    """
    value = _MARKDOWN_ESCAPES.sub(r"\1", sql).strip().rstrip(";")
    statements = sqlparse.parse(value)
    if len(statements) == 1:
        significant: List[Token] = []
        # get_type() identifies the outer statement only. Inspect every token
        # as writable CTEs can have an outer SELECT, and SELECT INTO writes too.
        for token in statements[0].flatten():
            if is_executable_comment(token):
                raise ReadOnlySqlError("查询中不允许包含可执行注释。")
            if (
                token.ttype in T.Keyword.DDL
                or token.ttype in T.Keyword.DCL
                or (token.ttype in T.Keyword.DML and token.normalized != "SELECT")
                or (token.ttype in T.Keyword and token.normalized == "INTO")
            ):
                raise ReadOnlySqlError("查询中不允许包含写入语句或 SELECT INTO。")
            if not token.is_whitespace and token.ttype not in T.Comment:
                significant.append(token)

        cte_col_parens = _collect_cte_column_list_parens(significant)
        for idx, token in enumerate(significant):
            if (
                token.ttype is T.Punctuation
                and token.value == "("
                and idx not in cte_col_parens
            ):
                fn_name, fn_start = _extract_identifier_before(significant, idx)
                if (
                    fn_name
                    and not _is_table_alias_column_list(significant, fn_start, idx)
                    and not _is_infix_glob_operator(significant, fn_name, fn_start)
                    and _is_blocked_function(fn_name)
                ):
                    raise ReadOnlySqlError(
                        f"查询中不允许调用高危或副作用函数: {fn_name}。"
                    )
            elif (
                idx >= 2
                and significant[idx - 1].ttype is T.Punctuation
                and significant[idx - 1].value == "."
                and significant[idx - 2].ttype is T.Punctuation
                and significant[idx - 2].value == ")"
            ):
                fn_name, _ = _parse_identifier_forward(significant, idx)
                if fn_name and _is_blocked_pg_implicit_call(fn_name):
                    raise ReadOnlySqlError(
                        f"查询中不允许调用高危或副作用函数: {fn_name}。"
                    )

        statement_type = statements[0].get_type()
        if statement_type == "SELECT":
            return value
        if _EXPLAIN_PREFIX.match(value):
            explained = sqlparse.parse(_EXPLAIN_PREFIX.sub("", value, count=1))
            if len(explained) == 1 and explained[0].get_type() == "SELECT":
                return value
    raise ReadOnlySqlError("仅支持单条只读 SELECT / WITH 查询及其 EXPLAIN。")
