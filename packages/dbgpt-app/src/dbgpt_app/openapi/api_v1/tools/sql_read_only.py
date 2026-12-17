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


class ReadOnlySqlError(ValueError):
    """Raised when SQL is not one read-only SELECT/WITH statement."""


def _is_blocked_function(name: str) -> bool:
    lowered = name.lower()
    return lowered in _BLOCKED_FUNCTIONS or lowered.startswith(
        _BLOCKED_FUNCTION_PREFIXES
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


def _extract_identifier_at(tokens: Sequence[Token], idx: int) -> Optional[str]:
    if idx < 0:
        return None
    tok = tokens[idx]
    raw = tok.value
    # Optional PostgreSQL UESCAPE '<char>' clause after U&"..."
    escape_char = "\\"
    if (
        idx >= 2
        and tokens[idx - 1].normalized == "UESCAPE"
        and len(raw) >= 3
        and raw[0] == "'"
        and raw[-1] == "'"
    ):
        escape_char = raw[1:-1]
        idx -= 2
        tok = tokens[idx]
        raw = tok.value
    if tok.ttype is T.Punctuation or tok.ttype in T.Operator:
        return None
    unquoted = _strip_quotes(raw)
    if (
        idx >= 2
        and tokens[idx - 1].value == "&"
        and tokens[idx - 2].value.upper() == "U"
        and raw.startswith('"')
        and raw.endswith('"')
    ):
        return _decode_pg_unicode_ident(unquoted, escape_char=escape_char)
    return unquoted


def _is_cte_column_list(tokens: Sequence[Token], open_paren_idx: int) -> bool:
    """Return True when ``<name> ( ... )`` is a CTE column-alias declaration."""
    name_idx = open_paren_idx - 1
    if name_idx <= 0:
        return False
    prev_tok = tokens[name_idx - 1]
    if prev_tok.normalized not in {"WITH", "RECURSIVE"} and prev_tok.value != ",":
        return False
    depth = 0
    for j in range(open_paren_idx, len(tokens)):
        if tokens[j].ttype is T.Punctuation and tokens[j].value == "(":
            depth += 1
        elif tokens[j].ttype is T.Punctuation and tokens[j].value == ")":
            depth -= 1
            if depth == 0:
                next_idx = j + 1
                if next_idx < len(tokens) and tokens[next_idx].normalized in {
                    "AS",
                    "MATERIALIZED",
                    "NOT",
                }:
                    return True
                return False
    return False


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

        for idx, token in enumerate(significant):
            if (
                token.ttype is T.Punctuation
                and token.value == "("
                and not _is_cte_column_list(significant, idx)
            ):
                fn_name = _extract_identifier_at(significant, idx - 1)
                if fn_name and _is_blocked_function(fn_name):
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
                fn_name = _extract_identifier_at(significant, idx)
                if fn_name and _is_blocked_function(fn_name):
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
