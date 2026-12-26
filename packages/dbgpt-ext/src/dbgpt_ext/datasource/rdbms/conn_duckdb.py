"""DuckDB connector."""

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Type

from sqlalchemy import create_engine, text

from dbgpt.core.awel.flow import (
    TAGS_ORDER_HIGH,
    ResourceCategory,
    auto_register_resource,
)
from dbgpt.datasource.parameter import BaseDatasourceParameters
from dbgpt.datasource.rdbms.base import RDBMSConnector
from dbgpt.util.i18n_utils import _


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
            SELECT t.table_name, c.column_name
            FROM duckdb_tables() AS t
            JOIN duckdb_columns() AS c
              ON t.database_name = c.database_name
             AND t.schema_name = c.schema_name
             AND t.table_name = c.table_name
            WHERE NOT t.internal
              AND NOT c.internal
              AND t.database_name = current_database()
              AND t.schema_name = COALESCE(
                  CAST(:schema_name AS VARCHAR),
                  current_schema()
              )
            ORDER BY t.table_oid, c.column_index
        """
        with self.session_scope() as session:
            cursor = session.execute(text(_sql), {"schema_name": self._schema or None})
            rows = cursor.fetchall()
        table_columns: Dict[str, List[str]] = {}
        for table_name, column_name in rows:
            table_columns.setdefault(table_name, []).append(column_name)
        return [
            f"{table_name}({','.join(columns)});"
            for table_name, columns in table_columns.items()
        ]
