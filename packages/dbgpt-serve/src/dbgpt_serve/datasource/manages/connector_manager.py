"""Connection manager."""

import json
import logging
import threading
import time
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple, Type

from dbgpt._private.pydantic import model_to_dict
from dbgpt.component import BaseComponent, ComponentType, SystemApp
from dbgpt.core.awel.flow import ResourceMetadata
from dbgpt.datasource.base import BaseConnector, BaseDatasourceParameters
from dbgpt.util.annotations import Deprecated
from dbgpt.util.configure.manager import _resolve_env_vars
from dbgpt.util.executor_utils import ExecutorFactory, blocking_func_to_async
from dbgpt.util.parameter_utils import _get_parameter_descriptions
from dbgpt_ext.datasource.schema import DBType
from dbgpt_serve.core import ResourceParameters, ResourceTypes

from ..api.schemas import DatasourceCreateRequest
from .connect_config_db import ConnectConfigDao, ConnectConfigEntity
from .db_conn_info import MASKED_PASSWORD, DBConfig

if TYPE_CHECKING:
    # TODO: Don't depend on the rag module.
    from dbgpt_serve.datasource.service.db_summary_client import DBSummaryClient

logger = logging.getLogger(__name__)


class ConnectorManager(BaseComponent):
    """Connector manager."""

    name = ComponentType.CONNECTOR_MANAGER

    # Default TTL for the connector cache below. The expensive part of
    # building a connector is SQLAlchemy ``MetaData.reflect(bind=engine)``
    # inside ``RDBMSConnector.__init__``, which on large schemas (e.g. an
    # MSSQL database with hundreds of tables) takes tens of seconds because
    # the dialect issues per-table reflection queries. Caching the
    # constructed connector lets that cost amortise across many chats.
    _CONNECTOR_CACHE_DEFAULT_TTL = 1800  # 30 minutes

    def __init__(self, system_app: SystemApp):
        """Create a new ConnectorManager."""
        self.storage = ConnectConfigDao()
        self.system_app = system_app
        self._db_summary_client: Optional["DBSummaryClient"] = None

        # Per-db_name cache of (created_at_unix_ts, connector_instance).
        # Lookups are cheap; we serialize them through ``_cache_lock`` to
        # avoid TOCTOU between get / set / pop.
        self._connector_cache: Dict[str, Tuple[float, BaseConnector]] = {}
        self._connector_generations: Dict[str, int] = {}
        self._connector_cache_lock = threading.Lock()
        # Per-db_name "creation" lock so that when many chats race for a
        # cold db_name only one of them runs the expensive reflection;
        # the others wait and reuse the same instance.
        self._connector_creation_locks: Dict[str, threading.Lock] = {}
        self._connector_cache_ttl = self._CONNECTOR_CACHE_DEFAULT_TTL

        super().__init__(system_app)

    def init_app(self, system_app: SystemApp):
        """Init component."""
        self.system_app = system_app

    def on_init(self):
        """Execute on init.

        Load all connector classes.
        """
        from dbgpt.datasource.rdbms.base import RDBMSConnector  # noqa: F401
        from dbgpt_ext.datasource.conn_neo4j import Neo4jConnector  # noqa: F401
        from dbgpt_ext.datasource.conn_spark import SparkConnector  # noqa: F401
        from dbgpt_ext.datasource.conn_tugraph import TuGraphConnector  # noqa: F401
        from dbgpt_ext.datasource.rdbms.conn_clickhouse import (  # noqa: F401
            ClickhouseConnector,
        )
        from dbgpt_ext.datasource.rdbms.conn_doris import DorisConnector  # noqa: F401
        from dbgpt_ext.datasource.rdbms.conn_duckdb import DuckDbConnector  # noqa: F401
        from dbgpt_ext.datasource.rdbms.conn_gaussdb import (  # noqa: F401
            GaussDBConnector,
        )
        from dbgpt_ext.datasource.rdbms.conn_hive import HiveConnector  # noqa: F401
        from dbgpt_ext.datasource.rdbms.conn_maxcompute import (  # noqa: F401
            MaxComputeConnector,
        )
        from dbgpt_ext.datasource.rdbms.conn_mssql import MSSQLConnector  # noqa: F401
        from dbgpt_ext.datasource.rdbms.conn_mysql import MySQLConnector  # noqa: F401
        from dbgpt_ext.datasource.rdbms.conn_oceanbase import (  # noqa: F401
            OceanBaseConnector,
        )
        from dbgpt_ext.datasource.rdbms.conn_openGauss import (  # noqa: F401
            openGaussConnector,
        )

        # 添加OracleConnector导入
        from dbgpt_ext.datasource.rdbms.conn_oracle import OracleConnector  # noqa: F401
        from dbgpt_ext.datasource.rdbms.conn_postgresql import (  # noqa: F401
            PostgreSQLConnector,
        )
        from dbgpt_ext.datasource.rdbms.conn_sqlite import SQLiteConnector  # noqa: F401
        from dbgpt_ext.datasource.rdbms.conn_starrocks import (  # noqa: F401
            StarRocksConnector,
        )
        from dbgpt_ext.datasource.rdbms.conn_vertica import (  # noqa: F401
            VerticaConnector,
        )
        from dbgpt_ext.datasource.rdbms.dialect.oceanbase.ob_dialect import (  # noqa: F401
            OBDialect,
        )

        from .connect_config_db import ConnectConfigEntity  # noqa: F401

    def before_start(self):
        """Execute before start."""
        from dbgpt_serve.datasource.service.db_summary_client import DBSummaryClient

        self._db_summary_client = DBSummaryClient(self.system_app)

    @property
    def db_summary_client(self) -> "DBSummaryClient":
        """Get DBSummaryClient."""
        if not self._db_summary_client:
            raise ValueError("DBSummaryClient is not initialized")
        return self._db_summary_client

    def _get_all_subclasses(
        self, cls: Type[BaseConnector]
    ) -> List[Type[BaseConnector]]:
        """Get all subclasses of cls."""
        subclasses = cls.__subclasses__()
        for subclass in subclasses:
            subclasses += self._get_all_subclasses(subclass)
        return subclasses

    @Deprecated(
        version="0.7.0", remove_version="0.8.0", alternative="get_supported_types"
    )
    def get_all_completed_types(self) -> List[DBType]:
        """Get all completed types."""
        support_types: List[DBType] = []
        for db_type in self._supported_types():
            db_type_enum = DBType.of_db_type(db_type)
            if db_type_enum:
                support_types.append(db_type_enum)
        return support_types

    def get_supported_types(self) -> ResourceTypes:
        """Get supported types."""
        support_type_params = []
        for db_type_name, cls in self._supported_types().items():
            db_type = DBType.of_db_type(db_type_name)
            if not db_type:
                continue
            param_cls = cls.param_class()
            parameters = _get_parameter_descriptions(param_cls)
            label = db_type.value()
            description = label
            metadata_name = f"_resource_metadata_{param_cls.__name__}"
            if hasattr(param_cls, metadata_name):
                flow_metadata: ResourceMetadata = getattr(param_cls, metadata_name)
                label = flow_metadata.label
                description = flow_metadata.description
            support_type_params.append(
                ResourceParameters(
                    name=db_type.value(),
                    label=label,
                    description=description,
                    parameters=parameters,
                )
            )
        return ResourceTypes(types=support_type_params)

    def _supported_types(self) -> Dict[str, Type[BaseConnector]]:
        """Get supported types."""
        chat_classes = self._get_all_subclasses(BaseConnector)
        support_types = {}
        for cls in chat_classes:
            if cls.db_type and cls.is_normal_type():
                db_type = DBType.of_db_type(cls.db_type)
                if db_type:
                    support_types[db_type.value()] = cls
        return support_types

    def get_cls_by_dbtype(self, db_type) -> Type[BaseConnector]:
        """Get class by db type."""
        chat_classes = self._get_all_subclasses(BaseConnector)  # type: ignore
        result = None
        for cls in chat_classes:
            if cls.db_type == db_type and cls.is_normal_type():
                result = cls
        if not result:
            raise ValueError("Unsupported Db Type！" + db_type)
        return result

    def get_connector(self, db_name: str):
        """Get or create a connection instance for ``db_name``.

        Constructed connectors are cached for ``_connector_cache_ttl``
        seconds (30 min by default). The motivation is that
        ``RDBMSConnector.__init__`` runs ``MetaData.reflect(bind=engine)``,
        which for a SQL Server database with ~900 tables takes ~60s because
        SQLAlchemy's MSSQL dialect reflects columns/PK/FK per table. Without
        this cache every chat invocation paid that cost; with it, only the
        first chat after a cold start (or after the TTL expires) is slow.

        Concurrency: a per-``db_name`` creation lock ensures that when
        several requests race for the same cold entry only one of them
        runs the slow reflection; the others wait and reuse it.

        Args:
            db_name (str): database name
        """
        now = time.time()
        with self._connector_cache_lock:
            cached = self._connector_cache.get(db_name)
            if cached and now - cached[0] < self._connector_cache_ttl:
                return cached[1]

        creation_lock = self._get_connector_creation_lock(db_name)
        with creation_lock:
            # Double-checked locking: another thread may have populated
            # the cache while we were waiting for the creation lock.
            with self._connector_cache_lock:
                cached = self._connector_cache.get(db_name)
                if cached and time.time() - cached[0] < self._connector_cache_ttl:
                    return cached[1]
                generation = self._connector_generations.get(db_name, 0)

            connector = self._build_connector(db_name)
            with self._connector_cache_lock:
                if self._connector_generations.get(db_name, 0) == generation:
                    self._connector_cache[db_name] = (time.time(), connector)
            return connector

    def _evict_connector_locked(self, db_name: str) -> Optional[BaseConnector]:
        """Bump ``db_name``'s generation and pop any cached connector.

        Caller must hold ``self._connector_cache_lock``.
        """
        self._connector_generations[db_name] = (
            self._connector_generations.get(db_name, 0) + 1
        )
        cached = self._connector_cache.pop(db_name, None)
        return cached[1] if cached is not None else None

    def invalidate_connector(self, db_name: str) -> None:
        """Drop the cached connector (if any) for ``db_name``.

        Call this after editing the datasource config, refreshing the
        schema, or deleting the datasource. The next ``get_connector``
        will rebuild from scratch. Best-effort disposal of the underlying
        SQLAlchemy engine is attempted so connections are released
        promptly rather than waiting for GC.
        """
        with self._connector_cache_lock:
            connector = self._evict_connector_locked(db_name)
        if connector is not None:
            self._dispose_connector(connector)

    def _invalidate_connector_in_background(self, db_name: str) -> None:
        """Evict ``db_name`` synchronously and dispose any engine off-thread.

        Used by legacy synchronous mutation methods that are called directly
        from FastAPI async routes, so cache eviction and generation bumps take
        effect before the route returns while ``engine.dispose()`` does not
        block the event loop.
        """
        with self._connector_cache_lock:
            connector = self._evict_connector_locked(db_name)
        if connector is None:
            return
        if self.system_app is not None:
            try:
                executor = self.system_app.get_component(
                    ComponentType.EXECUTOR_DEFAULT, ExecutorFactory
                ).create()  # type: ignore
                executor.submit(self._dispose_connector, connector)
                return
            except Exception as err:  # pragma: no cover - defensive fallback
                logger.debug(
                    "Falling back to daemon thread for connector disposal (%s): %s",
                    db_name,
                    err,
                )
        threading.Thread(
            target=self._dispose_connector,
            args=(connector,),
            daemon=True,
        ).start()

    def clear_connector_cache(self) -> None:
        """Drop all cached connectors. Useful for tests / shutdown hooks."""
        with self._connector_cache_lock:
            cache = self._connector_cache
            self._connector_cache = {}
            for db_name in set(cache) | set(self._connector_generations):
                self._connector_generations[db_name] = (
                    self._connector_generations.get(db_name, 0) + 1
                )
        for _, connector in cache.values():
            self._dispose_connector(connector)

    def _get_connector_creation_lock(self, db_name: str) -> threading.Lock:
        with self._connector_cache_lock:
            lock = self._connector_creation_locks.get(db_name)
            if lock is None:
                lock = threading.Lock()
                self._connector_creation_locks[db_name] = lock
            return lock

    @staticmethod
    def _dispose_connector(connector: BaseConnector) -> None:
        """Best-effort release of the SQLAlchemy engine, if any."""
        for attr in ("_engine", "engine"):
            engine = getattr(connector, attr, None)
            if engine is not None and hasattr(engine, "dispose"):
                try:
                    engine.dispose()
                except Exception as err:  # pragma: no cover - defensive
                    logger.debug(
                        "engine.dispose() failed while evicting connector cache: %s",
                        err,
                    )
                return

    def _build_connector(self, db_name: str):
        """Construct a fresh connector for ``db_name`` (no cache).

        This is the original body of ``get_connector`` prior to caching;
        kept as a private helper so the public ``get_connector`` method
        can stay focused on cache logic.
        """
        db_config = self.storage.get_db_config(db_name)

        pwd = db_config["db_pwd"]
        if pwd:
            db_config["db_pwd"] = _resolve_env_vars(pwd)

        db_type = DBType.of_db_type(db_config.get("db_type"))
        if not db_type:
            raise ValueError("Unsupported Db Type！" + db_config.get("db_type"))
        connect_instance = self.get_cls_by_dbtype(db_type.value())
        if db_type.is_file_db():
            db_path = db_config.get("db_path")
            return connect_instance.from_file_path(db_path)  # type: ignore
        elif db_type.value() == "oracle":
            logger.info("-------------Oracle Datasource------------")
            host = db_config.get("db_host")
            port = db_config.get("db_port")
            user = db_config.get("db_user")
            pwd = db_config.get("db_pwd")
            extConfig = db_config.get("ext_config")
            dbJson = json.loads(extConfig)
            service_name = dbJson.get("service_name", None)
            sid = (dbJson.get("sid", None),)
            return connect_instance.from_uri_db(  # type: ignore
                host=host, port=port, user=user, pwd=pwd, service_name=service_name
            )
        else:
            db_host = db_config.get("db_host")
            db_port = db_config.get("db_port")
            db_user = db_config.get("db_user")
            db_pwd = db_config.get("db_pwd")

            try:
                ext_config = db_config.get("ext_config")
                db_json = json.loads(ext_config) if ext_config else {}
                schema = db_json.get("schema", None)
            except (json.JSONDecodeError, TypeError):
                # Handle JSON decode failure and None/invalid types
                db_json = {}
                schema = None
            return connect_instance.from_uri_db(  # type: ignore
                host=db_host,
                port=db_port,
                user=db_user,
                pwd=db_pwd,
                db_name=db_name,
                schema=schema,
            )

    def _create_parameters(
        self, request: DatasourceCreateRequest
    ) -> BaseDatasourceParameters:
        """Create parameters."""
        db_type = DBType.of_db_type(request.type)
        if not db_type:
            raise ValueError("Unsupported Db Type！" + request.type)
        support_types = self._supported_types()
        if db_type.value() not in support_types:
            raise ValueError("Unsupported Db Type！" + request.type)
        cls = support_types[db_type.value()]
        param_cls = cls.param_class()
        # ignore_extra_fields is used to ignore extra fields in the request
        return param_cls.from_dict(request.params, ignore_extra_fields=True)

    def _get_param_cls(self, db_type: str) -> Type[BaseDatasourceParameters]:
        """Get param class."""
        support_types = self._supported_types()
        if db_type not in support_types:
            raise ValueError("Unsupported Db Type！" + db_type)
        cls = support_types[db_type]
        return cls.param_class()

    def create_connector(self, param: BaseDatasourceParameters) -> BaseConnector:
        """Create a new connector instance."""
        return param.create_connector()

    def saved_password(
        self,
        saved: Optional[ConnectConfigEntity],
        state: dict,
        datasource_id: Optional[int] = None,
    ) -> str:
        """Only reuse a stored password for the same connection target."""
        if (
            not saved
            or not saved.db_pwd
            or (datasource_id is not None and saved.id != datasource_id)
        ):
            raise ValueError("Enter the password for this datasource.")
        # Ports are stored as strings. MaxCompute has no port at all.
        for key in ("db_type", "db_name", "db_host", "db_port", "db_user"):
            if key not in state:
                continue
            value, expected = state[key], getattr(saved, key)
            if key == "db_port":
                value, expected = str(value), str(expected)
            if value != expected:
                raise ValueError("Connection target changed. Re-enter the password.")
        if "ext_config" in state:
            # Some connectors keep parts of the target in their extra parameters.
            cls = self._get_param_cls(saved.db_type)
            previous = cls.from_persisted_state(
                model_to_dict(self.storage.to_response(saved))
            )
            current = cls.from_persisted_state(state)
            target_fields = ("driver", "username", "auth", "service_name", "sid")
            if any(
                getattr(previous, k, None) != getattr(current, k, None)
                for k in target_fields
            ):
                raise ValueError("Connection target changed. Re-enter the password.")
        return saved.db_pwd

    def _legacy_password(self, db_info: DBConfig) -> str:
        if not db_info.reuse_password:
            return db_info.db_pwd
        saved = self.storage.get_by_names(db_info.db_name)
        return self.saved_password(saved, model_to_dict(db_info))

    @Deprecated(
        version="0.7.0",
        remove_version="0.8.0",
        alternative="test_connection",
    )
    def test_connect(self, db_info: DBConfig) -> BaseConnector:
        """Test connectivity.

        (Deprecated) Use test_connection instead.

        Args:
            db_info (DBConfig): db connect info.

        Returns:
            BaseConnector: connector instance.

        Raises:
            ValueError: Test connect Failure.
        """
        password = self._legacy_password(db_info)
        try:
            db_type = DBType.of_db_type(db_info.db_type)
            if not db_type:
                raise ValueError("Unsupported Db Type！" + db_info.db_type)
            connect_instance = self.get_cls_by_dbtype(db_type.value())
            if db_type.is_file_db():
                db_path = db_info.file_path
                return connect_instance.from_file_path(db_path)  # type: ignore
            else:
                db_name = db_info.db_name
                db_host = db_info.db_host
                db_port = db_info.db_port
                db_user = db_info.db_user
                return connect_instance.from_uri_db(  # type: ignore
                    host=db_host,
                    port=db_port,
                    user=db_user,
                    pwd=_resolve_env_vars(password)
                    if db_info.reuse_password
                    else password,
                    db_name=db_name,
                )
        except Exception as e:
            if db_info.reuse_password:
                raise ValueError("Check the connection target and password.") from None
            logger.error(f"{db_info.db_name} Test connect Failure!{str(e)}")
            raise ValueError(f"{db_info.db_name} Test connect Failure!{str(e)}")

    def test_connection(self, request: DatasourceCreateRequest) -> bool:
        """Test connection.

        Args:
            request (DatasourceCreateRequest): The request.

        Returns:
            bool: True if connection is successful.
        """
        param = self._create_parameters(request)
        reuse = False
        for key, column in param._persisted_state_mapping().items():
            if column != "db_pwd" or not request.params.get(key):
                continue
            pwd = request.params[key]
            reuse = pwd == MASKED_PASSWORD and not request.password_changed
            if reuse:
                state = param.persisted_state()
                saved = self.storage.get_by_names(state["db_name"])
                pwd = self.saved_password(saved, state, request.id)
            # Resolve the temporary connector only. The same request may be saved.
            setattr(param, key, _resolve_env_vars(pwd))
        try:
            _connector = self.create_connector(param)
            return True
        except Exception as e:
            if reuse:
                raise ValueError("Check the connection target and password.") from None
            logger.error(f"Test connection Failure!{str(e)}")
            raise ValueError(f"Test connection Failure!{str(e)}")

    def get_db_list(self, db_name: Optional[str] = None, user_id: Optional[str] = None):
        """Get db list."""
        return self.storage.get_db_list(db_name, user_id)

    @Deprecated(
        version="0.7.0",
        remove_version="0.8.0",
    )
    def delete_db(self, db_name: str):
        """Delete db connect info."""
        res = self.storage.delete_db(db_name)
        self._invalidate_connector_in_background(db_name)
        return res

    @Deprecated(
        version="0.7.0",
        remove_version="0.8.0",
    )
    def edit_db(self, db_info: DBConfig):
        """Edit db connect info."""
        res = self.storage.update_db_info(
            db_info.db_name,
            db_info.db_type,
            db_info.file_path,
            db_info.db_host,
            db_info.db_port,
            db_info.db_user,
            self._legacy_password(db_info),
            db_info.comment,
        )
        self._invalidate_connector_in_background(db_info.db_name)
        return res

    async def async_db_summary_embedding(self, db_name, db_type):
        """Async db summary embedding."""
        executor = self.system_app.get_component(
            ComponentType.EXECUTOR_DEFAULT, ExecutorFactory
        ).create()  # type: ignore
        await blocking_func_to_async(executor, self.invalidate_connector, db_name)
        executor.submit(self.db_summary_client.db_summary_embedding, db_name, db_type)
        return True

    @Deprecated(
        version="0.7.0",
        remove_version="0.8.0",
    )
    def add_db(self, db_info: DBConfig, user_id: Optional[str] = None):
        """Add db connect info.

        Args:
            db_info (DBConfig): db connect info.
        """
        logger.info("Adding datasource %s", db_info.db_name)
        if db_info.reuse_password:
            raise ValueError("Enter a password for the new datasource.")
        try:
            db_type = DBType.of_db_type(db_info.db_type)
            if not db_type:
                raise ValueError("Unsupported Db Type！" + db_info.db_type)
            if db_type.is_file_db():
                self.storage.add_file_db(
                    db_info.db_name,
                    db_info.db_type,
                    db_info.file_path,
                    db_info.comment,
                    user_id,
                )
            else:
                self.storage.add_url_db(
                    db_info.db_name,
                    db_info.db_type,
                    db_info.db_host,
                    db_info.db_port,
                    db_info.db_user,
                    db_info.db_pwd,
                    db_info.comment,
                    user_id,
                )
            self._invalidate_connector_in_background(db_info.db_name)
            # async embedding
            executor = self.system_app.get_component(
                ComponentType.EXECUTOR_DEFAULT, ExecutorFactory
            ).create()  # type: ignore
            executor.submit(
                self.db_summary_client.db_summary_embedding,
                db_info.db_name,
                db_info.db_type,
            )
        except Exception as e:
            raise ValueError("Add db connect info error!" + str(e))

        return True
