"""Validate model-supplied SQL as a single read-only statement."""

import re
from typing import List, Tuple

import sqlglot
import sqlparse
from sqlglot import expressions as exp
from sqlglot.errors import ParseError as SqlglotParseError
from sqlparse import tokens as T
from sqlparse.sql import Token

_MARKDOWN_ESCAPES = re.compile(r"\\([_`*])")
_EXPLAIN_PREFIX = re.compile(
    r"^EXPLAIN\s+(?:QUERY\s+PLAN\s+|ANALYZE\s+)?", re.IGNORECASE
)
_EXECUTABLE_COMMENT_PREFIXES = ("/*!", "/*m!")
_PARSE_DIALECTS: Tuple[str, ...] = ("postgres", "mysql", "sqlite", "duckdb")

_ALLOWED_ROOT_TYPES = (exp.Select, exp.Union, exp.Intersect, exp.Except)
_DISALLOWED_NODE_TYPES = tuple(
    getattr(exp, name)
    for name in (
        "Alter",
        "Attach",
        "Call",
        "Command",
        "Commit",
        "Copy",
        "Create",
        "Delete",
        "Detach",
        "Drop",
        "Grant",
        "Insert",
        "Into",
        "LoadData",
        "Lock",
        "Merge",
        "Pragma",
        "Revoke",
        "Rollback",
        "Set",
        "Transaction",
        "TruncateTable",
        "Update",
    )
    if hasattr(exp, name)
)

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

# PostgreSQL-specific functions invocable via implicit 1-arg ``(expr).func`` syntax.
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


def is_executable_comment(token: Token) -> bool:
    """Return True for MySQL ``/*! ... */`` and MariaDB ``/*M! ... */`` comments."""
    return token.ttype in T.Comment.Multiline and token.value.lower().startswith(
        _EXECUTABLE_COMMENT_PREFIXES
    )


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


def _preprocess_for_ast(sql: str) -> str:
    """Reject executable comments, strip safe comments, and decode ``U&"..."``."""
    statements = sqlparse.parse(sql)
    if len(statements) != 1:
        raise ReadOnlySqlError("仅支持单条只读 SELECT / WITH 查询及其 EXPLAIN。")

    tokens: List[Token] = []
    for token in statements[0].flatten():
        if is_executable_comment(token):
            raise ReadOnlySqlError("查询中不允许包含可执行注释。")
        if token.ttype in T.Comment:
            tokens.append(Token(T.Whitespace, " "))
        else:
            tokens.append(token)

    # Decode PostgreSQL U&"..." [UESCAPE '<ch>'] identifiers outside strings/comments
    # so sqlglot sees the exact identifier name PostgreSQL will resolve.
    out: List[str] = []
    i = 0
    n = len(tokens)
    while i < n:
        if (
            i + 2 < n
            and tokens[i].value.upper() == "U"
            and tokens[i + 1].value == "&"
            and tokens[i + 2].value.startswith('"')
            and tokens[i + 2].value.endswith('"')
        ):
            raw_inner = tokens[i + 2].value[1:-1].replace('""', '"')
            next_i = i + 3
            escape_char = "\\"
            j = next_i
            while j < n and tokens[j].is_whitespace:
                j += 1
            if j < n and tokens[j].normalized == "UESCAPE":
                k = j + 1
                while k < n and tokens[k].is_whitespace:
                    k += 1
                if (
                    k < n
                    and len(tokens[k].value) >= 3
                    and tokens[k].value.startswith("'")
                    and tokens[k].value.endswith("'")
                ):
                    escape_char = tokens[k].value[1:-1]
                    next_i = k + 1
            decoded = _decode_pg_unicode_ident(raw_inner, escape_char=escape_char)
            escaped_ident = decoded.replace('"', '""')
            out.append(f'"{escaped_ident}"')
            i = next_i
            continue
        out.append(tokens[i].value)
        i += 1

    normalized = "".join(out).strip()
    if _EXPLAIN_PREFIX.match(normalized):
        normalized = _EXPLAIN_PREFIX.sub("", normalized, count=1).strip()
    return normalized


def _validate_ast(statement: exp.Expression) -> None:
    if not isinstance(statement, _ALLOWED_ROOT_TYPES):
        raise ReadOnlySqlError("仅支持单条只读 SELECT / WITH 查询及其 EXPLAIN。")

    for node in statement.walk():
        if isinstance(node, _DISALLOWED_NODE_TYPES):
            raise ReadOnlySqlError("查询中不允许包含写入语句或 SELECT INTO。")
        if isinstance(node, exp.Func):
            fn_name = node.name if isinstance(node, exp.Anonymous) else node.sql_name()
            if fn_name and _is_blocked_function(str(fn_name)):
                raise ReadOnlySqlError(f"查询中不允许调用高危或副作用函数: {fn_name}。")
        elif isinstance(node, exp.Dot) and isinstance(node.expression, exp.Identifier):
            field_name = node.expression.name
            if field_name and _is_blocked_pg_implicit_call(field_name):
                raise ReadOnlySqlError(
                    f"查询中不允许调用高危或副作用函数: {field_name}。"
                )


def read_only_sql(sql: str) -> str:
    """Normalize ``sql`` and reject anything that could modify the database.

    Rejects MySQL/MariaDB executable comments, parses with ``sqlglot`` across
    supported SQL dialects (failing closed on unparseable or multi-statement
    input), and validates every parsed AST for disallowed write/control nodes
    and side-effect function calls.
    """
    value = _MARKDOWN_ESCAPES.sub(r"\1", sql).strip().rstrip(";")
    if not value:
        raise ReadOnlySqlError("仅支持单条只读 SELECT / WITH 查询及其 EXPLAIN。")

    candidate = _preprocess_for_ast(value)
    if not candidate:
        raise ReadOnlySqlError("仅支持单条只读 SELECT / WITH 查询及其 EXPLAIN。")

    parsed_any = False
    for dialect in _PARSE_DIALECTS:
        try:
            statements = sqlglot.parse(candidate, read=dialect)
        except SqlglotParseError:
            continue
        non_empty = [stmt for stmt in statements if stmt is not None]
        if len(non_empty) > 1:
            raise ReadOnlySqlError("仅支持单条只读 SELECT / WITH 查询及其 EXPLAIN。")
        if len(non_empty) != 1:
            continue
        stmt = non_empty[0]
        if isinstance(stmt, exp.Command):
            continue
        _validate_ast(stmt)
        parsed_any = True

    if not parsed_any:
        raise ReadOnlySqlError("仅支持单条只读 SELECT / WITH 查询及其 EXPLAIN。")
    return value
