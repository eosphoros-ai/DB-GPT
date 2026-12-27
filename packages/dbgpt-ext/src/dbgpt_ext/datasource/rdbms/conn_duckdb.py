"""DuckDB connector."""

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple, Type

from sqlalchemy import create_engine, text

from dbgpt.core.awel.flow import (
    TAGS_ORDER_HIGH,
    ResourceCategory,
    auto_register_resource,
)
from dbgpt.datasource.parameter import BaseDatasourceParameters
from dbgpt.datasource.rdbms.base import RDBMSConnector
from dbgpt.util.i18n_utils import _

_ASCII_LOWER_TABLE = str.maketrans(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "abcdefghijklmnopqrstuvwxyz",
)


def _fold_identifier(name: str) -> str:
    """Fold ASCII letters to lowercase to match DuckDB identifier semantics."""
    return name.translate(_ASCII_LOWER_TABLE)


@auto_register_resource(
    label=_("DuckDB datasource"),
    category=ResourceCategory.DATABASE,
    tags={"order": TAGS_ORDER_HIGH},
    description=_("In-memory analytical database with efficient query processing."),
)
@dataclass
class DuckDbConnectorParameters(BaseDatasourceParameters):
    """DuckDB connection parameters."""

    __type__ = "duckdb"
    path: str = field(metadata={"help": _("Path to the DuckDB file.")})
    driver: str = field(
        default="duckdb",
        metadata={
            "help": _("Driver name for DuckDB, default is duckdb."),
        },
    )

    def create_connector(self) -> "DuckDbConnector":
        """Create DuckDB connector."""
        return DuckDbConnector.from_parameters(self)

    def db_url(self, ssl=False, charset=None):
        """Get the database URL."""
        return f"{self.driver}:///{self.path}"


class DuckDbConnector(RDBMSConnector):
    """DuckDB connector."""

    db_type: str = "duckdb"
    db_dialect: str = "duckdb"

    @classmethod
    def param_class(cls) -> Type[DuckDbConnectorParameters]:
        """Return the parameter class."""
        return DuckDbConnectorParameters

    @classmethod
    def from_parameters(
        cls, parameters: DuckDbConnectorParameters
    ) -> "DuckDbConnector":
        """Create a new DuckDBConnector from parameters."""
        return cls.from_uri(parameters.db_url())

    @classmethod
    def from_file_path(
        cls, file_path: str, engine_args: Optional[dict] = None, **kwargs: Any
    ) -> RDBMSConnector:
        """Construct a SQLAlchemy engine from URI."""
        _engine_args = engine_args or {}
        return cls(create_engine("duckdb:///" + file_path, **_engine_args), **kwargs)

    def get_users(self):
        """Get users."""
        with self.session_scope() as session:
            cursor = session.execute(
                text(
                    "SELECT * FROM sqlite_master WHERE type = 'table' AND "
                    "name = 'duckdb_sys_users';"
                )
            )
            users = cursor.fetchall()
            return [(user[0], user[1]) for user in users]

    def get_grants(self):
        """Get grants."""
        return []

    def get_collation(self):
        """Get collation."""
        return "UTF-8"

    def get_charset(self):
        """Get character_set of current database."""
        return "UTF-8"

    def get_table_comments(self, db_name: str):
        """Get table comments."""
        with self.session_scope() as session:
            cursor = session.execute(
                text(
                    """
                    SELECT name, sql FROM sqlite_master WHERE type='table'
                    """
                )
            )
            table_comments = cursor.fetchall()
            return [
                (table_comment[0], table_comment[1]) for table_comment in table_comments
            ]

    def table_simple_info(self) -> Iterable[str]:
        """Get table simple info."""
        _sql = """
            SELECT
                current_database(),
                current_schema(),
                current_schemas(false),
                t.database_oid,
                t.schema_oid,
                t.table_oid,
                t.database_name,
                t.schema_name,
                t.table_name,
                t.temporary,
                c.column_name
            FROM duckdb_tables() AS t
            JOIN duckdb_columns() AS c
              ON t.database_oid = c.database_oid
             AND t.schema_oid = c.schema_oid
             AND t.table_oid = c.table_oid
            WHERE NOT t.internal
              AND NOT c.internal
            ORDER BY
                t.temporary ASC,
                t.database_oid ASC,
                t.schema_oid ASC,
                t.table_oid ASC,
                c.column_index ASC
        """
        with self.session_scope() as session:
            rows = session.execute(text(_sql)).fetchall()

        if not rows:
            return []

        configured_schema = self._schema or None
        cur_db = _fold_identifier(rows[0][0])
        if configured_schema is not None:
            raw_schemas = [configured_schema]
        else:
            raw_schemas = list(rows[0][2] or []) or [rows[0][1]]

        schema_rank: Dict[str, int] = {}
        for idx, schema in enumerate(raw_schemas):
            schema_rank.setdefault(_fold_identifier(schema), idx + 1)

        candidates: Dict[Tuple[int, int, int, int], Tuple[str, List[str]]] = {}
        for row in rows:
            (
                db_oid,
                schema_oid,
                table_oid,
                db_name,
                schema_name,
                table_name,
                is_temp,
                column_name,
            ) = row[3:]
            if is_temp:
                if configured_schema is not None:
                    continue
                rank = 0
            elif _fold_identifier(db_name) == cur_db:
                rank = schema_rank.get(_fold_identifier(schema_name), -1)
                if rank < 0:
                    continue
            else:
                continue

            key = (rank, db_oid, schema_oid, table_oid)
            candidates.setdefault(key, (table_name, []))[1].append(column_name)

        seen_names: Set[str] = set()
        selected: List[Tuple[int, int, int, str, List[str]]] = []
        for (rank, _db_oid, _schema_oid, table_oid), (table_name, columns) in sorted(
            candidates.items()
        ):
            folded_name = _fold_identifier(table_name)
            if folded_name in seen_names:
                continue
            seen_names.add(folded_name)
            selected.append(
                (1 if rank == 0 else 0, rank, table_oid, table_name, columns)
            )

        selected.sort(key=lambda item: (item[0], item[1], item[2]))
        return [
            f"{table_name}({','.join(columns)});"
            for _is_temp, _rank, _oid, table_name, columns in selected
        ]
