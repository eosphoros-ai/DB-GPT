"""GraphStoreAdapter factory."""

import logging

from dbgpt.storage.graph_store.base import GraphStoreBase
from dbgpt_ext.storage.graph_store.hydradb_store import HydraDBStore
from dbgpt_ext.storage.graph_store.neo4j_store import Neo4jStore
from dbgpt_ext.storage.graph_store.tugraph_store import TuGraphStore
from dbgpt_ext.storage.knowledge_graph.community.base import GraphStoreAdapter
from dbgpt_ext.storage.knowledge_graph.community.hydradb_store_adapter import (
    HydraDBStoreAdapter,
)
from dbgpt_ext.storage.knowledge_graph.community.neo4j_store_adapter import (
    Neo4jStoreAdapter,
)
from dbgpt_ext.storage.knowledge_graph.community.tugraph_store_adapter import (
    TuGraphStoreAdapter,
)

logger = logging.getLogger(__name__)


class GraphStoreAdapterFactory:
    """Factory for community store adapter."""

    @staticmethod
    def create(graph_store: GraphStoreBase) -> GraphStoreAdapter:
        """Create a GraphStoreAdapter instance.

        Args:
            - graph_store_type: graph store type Memory, TuGraph, Neo4j, HydraDB
        """
        if isinstance(graph_store, TuGraphStore):
            return TuGraphStoreAdapter(graph_store)
        elif isinstance(graph_store, Neo4jStore):
            # Neo4j has its own adapter due to different syntax and data model
            return Neo4jStoreAdapter(graph_store)
        elif isinstance(graph_store, HydraDBStore):
            return HydraDBStoreAdapter(graph_store)
        else:
            raise Exception(
                "create community store adapter for %s failed",
                graph_store.__class__.__name__,
            )
