"""HydraDB graph store.

HydraDB speaks Bolt and a subset of openCypher, and keeps the graph in object
storage. This store uses the ``neo4j`` driver DB-GPT already ships with the
``graph_rag`` extra. It does not use ``Neo4jConnector``: that connector runs
``SHOW DATABASES``, ``CALL db.labels()``, and explicit transactions, which
HydraDB rejects.

Node identity is a caller-supplied non-negative integer. DB-GPT vertex ids are
strings, so callers should go through :class:`HydraDBStoreAdapter`, which maps
each ``(label, vid)`` to a stable integer and stores the original string on
the ``vid`` property.
"""

import base64
import logging
import os
from dataclasses import dataclass, field
from typing import Any, List, Optional

from dbgpt.core.awel.flow import Parameter, ResourceCategory, register_resource
from dbgpt.storage.graph_store.base import GraphStoreBase, GraphStoreConfig
from dbgpt.storage.graph_store.graph import GraphElemType
from dbgpt.util.i18n_utils import _

logger = logging.getLogger(__name__)

# HydraDB node and relationship ids are non-negative integers below 2**63.
_ID_MASK = (1 << 63) - 1


def stable_int_id(text: str) -> int:
    """Map ``text`` to a stable integer in ``[0, 2**63)``.

    blake2b-64 folded to 63 bits. The same text always maps to the same id,
    which is what makes ``MERGE`` on ``id`` idempotent across restarts.
    """
    import hashlib

    digest = hashlib.blake2b(text.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big") & _ID_MASK


def vertex_key(label: str, vid: str) -> int:
    """Integer node id for a DB-GPT vertex.

    The label is part of the key so a chunk and an entity that happen to share
    a string id stay distinct nodes.
    """
    return stable_int_id(f"{label}:{vid}")


def scoped_database(base: str, space: Optional[str]) -> str:
    """Return the HydraDB database name for one knowledge space.

    HydraDB tenant names look like ``<base>.scope1.<tenant>._``, with the
    tenant encoded as URL-safe unpadded base64. A store that already has a
    tenant name is left alone. Without a space name the base graph id is used.
    """
    if not space:
        return base
    if ".scope1." in base:
        return base
    tenant = base64.urlsafe_b64encode(space.encode("utf-8")).decode("ascii")
    tenant = tenant.rstrip("=")
    return f"{base}.scope1.{tenant}._"


def edge_key(rel_type: str, src_vid: str, dst_vid: str, name: str) -> int:
    """Integer relationship id.

    HydraDB treats this id as part of relationship identity, so two predicates
    between the same pair (``knows`` and ``works_with``) stay two edges, and
    writing the same predicate again updates that edge instead of adding one.
    """
    return stable_int_id(f"{rel_type}:{src_vid}:{dst_vid}:{name}")


@register_resource(
    _("HydraDB Graph Config"),
    "hydradb_config",
    category=ResourceCategory.KNOWLEDGE_GRAPH,
    description=_("HydraDB config."),
    parameters=[
        Parameter.build_from(
            _("host"),
            "host",
            str,
            optional=True,
            default="127.0.0.1",
            description=_("HydraDB Bolt host"),
        ),
        Parameter.build_from(
            _("port"),
            "port",
            int,
            optional=True,
            default=7687,
            description=_("HydraDB Bolt port"),
        ),
        Parameter.build_from(
            _("username"),
            "username",
            str,
            optional=True,
            default="hydradb",
            description=_("HydraDB username (any non-empty value)"),
        ),
        Parameter.build_from(
            _("password"),
            "password",
            str,
            optional=True,
            default="",
            description=_("HydraDB bearer token, sent as the Bolt password"),
        ),
        Parameter.build_from(
            _("database"),
            "database",
            str,
            optional=True,
            default="default",
            description=_("HydraDB graph id"),
        ),
    ],
)
@dataclass
class HydraDBStoreConfig(GraphStoreConfig):
    """HydraDB store config."""

    __type__ = "hydradb"

    host: str = field(
        default="127.0.0.1",
        metadata={"description": "HydraDB Bolt host"},
    )
    port: int = field(
        default=7687,
        metadata={"description": "HydraDB Bolt port"},
    )
    username: str = field(
        default="hydradb",
        metadata={"description": "Bolt username. HydraDB accepts any non-empty value."},
    )
    password: str = field(
        default="",
        metadata={
            "description": (
                "HydraDB bearer token. Bolt has no separate token field, "
                "so the token is the password."
            )
        },
    )
    database: str = field(
        default="default",
        metadata={"description": "HydraDB graph id. Bolt database= selects it."},
    )
    vertex_type: str = field(
        default=GraphElemType.ENTITY.value,
        metadata={"description": "The type of vertex, `entity` by default."},
    )
    document_type: str = field(
        default=GraphElemType.DOCUMENT.value,
        metadata={"description": "The type of document vertex, `document` by default."},
    )
    chunk_type: str = field(
        default=GraphElemType.CHUNK.value,
        metadata={"description": "The type of chunk vertex, `chunk` by default."},
    )
    edge_type: str = field(
        default=GraphElemType.RELATION.value,
        metadata={"description": "The type of relation edge, `relation` by default."},
    )
    include_type: str = field(
        default=GraphElemType.INCLUDE.value,
        metadata={"description": "The type of include edge, `include` by default."},
    )
    next_type: str = field(
        default=GraphElemType.NEXT.value,
        metadata={"description": "The type of next edge, `next` by default."},
    )
    enable_summary: bool = field(
        default=True,
        metadata={"description": "Enable graph community summary or not."},
    )
    enable_similarity_search: bool = field(
        default=False,
        metadata={
            "description": (
                "Not supported. HydraDB has no vector index. Leave this false."
            )
        },
    )


class HydraDBConnector:
    """Auto-commit Bolt session wrapper.

    HydraDB rejects ``BEGIN`` / ``COMMIT`` / ``ROLLBACK``. Every call is one
    ``session.run`` and commits on its own.
    """

    def __init__(self, driver: Any, database: str) -> None:
        self._driver = driver
        self._database = database
        self._closed = False

    @classmethod
    def connect(
        cls,
        host: str,
        port: int,
        user: str,
        password: str,
        database: str,
    ) -> "HydraDBConnector":
        """Open a Bolt driver and check that the server accepts the token."""
        try:
            from neo4j import GraphDatabase
        except ImportError as err:
            raise ImportError(
                "neo4j package is not installed, please install it with "
                "`pip install neo4j` or `uv sync --extra graph_rag`"
            ) from err

        if not user:
            raise ValueError(
                "HydraDB requires a non-empty username. "
                "Any value works; the bearer token is the password."
            )
        driver = GraphDatabase.driver(f"bolt://{host}:{port}", auth=(user, password))
        driver.verify_connectivity()
        return cls(driver, database)

    def run(self, query: str, fetch: str = "all", **params: Any) -> List[Any]:
        """Run one auto-commit Cypher statement.

        ``fetch`` is accepted so callers written against ``Neo4jConnector.run``
        keep working. HydraDB has no explicit transaction to stream inside, so
        the result is always collected before the session closes.
        """
        del fetch  # auto-commit only; the session cannot stay open
        if self._closed:
            raise RuntimeError("HydraDB connection is closed")
        with self._driver.session(database=self._database) as session:
            try:
                result = session.run(query, **params)
                return list(result)
            except Exception as exc:
                raise Exception(
                    f"Query execution failed: {exc}\nQuery: {query}"
                ) from exc

    def close(self) -> None:
        """Close the Bolt driver."""
        if self._closed:
            return
        self._driver.close()
        self._closed = True


class HydraDBStore(GraphStoreBase):
    """HydraDB graph store."""

    def __init__(
        self,
        config: HydraDBStoreConfig,
        connector: Optional[HydraDBConnector] = None,
    ) -> None:
        """Initialize the store.

        ``connector`` is for tests. Production constructs the Bolt driver from
        ``config`` and the ``HYDRADB_*`` environment variables.
        """
        self._config = config
        # Match Neo4jStore: a non-empty config value wins over the environment.
        self._host = config.host or os.getenv("HYDRADB_HOST", "127.0.0.1")
        if config.port:
            self._port = int(config.port)
        else:
            self._port = int(os.getenv("HYDRADB_PORT", "7687"))
        self._username = config.username or os.getenv("HYDRADB_USER", "hydradb")
        self._password = (
            config.password
            or os.getenv("HYDRADB_TOKEN")
            or os.getenv("HYDRADB_PASSWORD")
            or ""
        )
        base_database = config.database or os.getenv("HYDRADB_DATABASE", "default")
        self._graph_name = getattr(config, "name", None)
        # Each knowledge space gets its own HydraDB tenant so truncate() on one
        # space cannot delete another space that shares the same graph id.
        self._database = scoped_database(base_database, self._graph_name)
        self.enable_summary = bool(config.enable_summary) or (
            os.getenv("GRAPH_COMMUNITY_SUMMARY_ENABLED", "").lower() == "true"
        )
        requested_similarity = bool(config.enable_similarity_search) or (
            os.getenv("SIMILARITY_SEARCH_ENABLED", "").lower() == "true"
        )
        # HydraDB has no vector index. Leaving this true makes GraphRetriever
        # send vectors, which the adapter skips, and retrieval comes back empty.
        self.enable_similarity_search = False
        if requested_similarity:
            logger.warning(
                "HydraDB has no vector index. enable_similarity_search and "
                "SIMILARITY_SEARCH_ENABLED are ignored and stay false."
            )

        if connector is not None:
            self.conn = connector
        else:
            self.conn = HydraDBConnector.connect(
                host=self._host,
                port=self._port,
                user=self._username,
                password=self._password,
                database=self._database,
            )

    def get_config(self) -> HydraDBStoreConfig:
        """Get the HydraDB store config."""
        return self._config

    def is_exist(self, name: str) -> bool:
        """Report whether this store can see ``name``.

        HydraDB does not implement ``SHOW DATABASES``. The Bolt ``database``
        is the tenant this store already connected to. A live connection means
        that tenant is available.
        """
        del name
        return not getattr(self.conn, "_closed", False)
