# Graph RAG


In this example, we will show how to use the Graph RAG framework in DB-GPT. Using a graph database to implement RAG can, to some extent, alleviate the uncertainty and interpretability issues brought about by vector database retrieval.

You can refer to the python example file `DB-GPT/examples/rag/graph_rag_example.py` in the source code. This example demonstrates how to load knowledge from a document and store it in a graph store. Subsequently, it recalls knowledge relevant to your question by searching for triplets in the graph store.


### Install Dependencies

First, you need to install the `dbgpt graph_rag` library.

```bash
uv sync --all-packages \
--extra "base" \
--extra "proxy_openai" \
--extra "rag" \
--extra "storage_chromadb" \
--extra "dbgpts" \
--extra "graph_rag"
````

### Prepare Graph Database

To store the knowledge in graph, we need an graph database, [TuGraph](https://github.com/TuGraph-family/tugraph-db) is the first graph database supported by DB-GPT.

Visit github repository of TuGraph to view [Quick Start](https://tugraph-db.readthedocs.io/zh-cn/latest/3.quick-start/1.preparation.html#id5) document, follow the instructions to pull the TuGraph database docker image (latest / version >= 4.5.1) and launch it.

```
docker pull tugraph/tugraph-runtime-centos7:4.5.1
docker run -d -p 7070:7070  -p 7687:7687 -p 9090:9090 --name tugraph_demo tugraph/tugraph-runtime-centos7:latest lgraph_server -d run --enable_plugin true
```

The default port for the bolt protocol is `7687`.

> **Download Tips:**
> 
> There is also a corresponding version of the TuGraph Docker image package on OSS. You can also directly download and import it.
> 
> ```
> wget 'https://tugraph-web.oss-cn-beijing.aliyuncs.com/tugraph/tugraph-4.5.1/tugraph-runtime-centos7-4.5.1.tar' -O tugraph-runtime-centos7-4.5.1.tar
> docker load -i tugraph-runtime-centos7-4.5.1.tar
> ```



### TuGraph Configuration

Set variables below in `configs/dbgpt-graphrag.toml` file, let DB-GPT know how to connect to TuGraph.

```
[rag.storage.graph]
type = "TuGraph"
host="127.0.0.1"
port=7687
username="admin"
password="73@TuGraph"
enable_summary="True"
enable_similarity_search="True"
```

### HydraDB

[HydraDB](https://github.com/hydra-db/hydradb) is an optional graph store for the same GraphRAG pipeline. It speaks Bolt and stores the graph in object storage (an S3-compatible bucket, or a local directory), so the graph is still there after a restart without a Neo4j or TuGraph server. DB-GPT talks to it with the `neo4j` Python driver that the `graph_rag` extra already installs. No extra package is required.

A local node, from the HydraDB README. On Linux the container runs as uid 10001, so the mounted directories have to be owned by that user or the process exits with `Permission denied`.

```bash
mkdir -p .hydradb/store
printf '%s\n' 'local-development-token-32-bytes' > .hydradb/auth-token
chmod 600 .hydradb/auth-token
# Linux only:
# sudo chown -R 10001:10001 .hydradb/store .hydradb/auth-token

docker run -d --name hydradb \
  -p 127.0.0.1:7687:7687 -p 127.0.0.1:8443:8443 -p 127.0.0.1:9090:9090 \
  -v "$PWD/.hydradb/store:/data" \
  -v "$PWD/.hydradb/auth-token:/run/secrets/auth-token:ro" \
  -e CLOUD_PROVIDER=local -e LOCAL_PATH=/data \
  -e GRAPH_NAMESPACE=default -e GRAPH_ID=default \
  -e GRAPH_CELL_ID=cell-0 -e GRAPH_CELLS=cell-0 -e GRAPH_NODE_ID=node-0 \
  -e GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 \
  -e GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687 \
  -e GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token -e GRAPH_ALLOW_PLAINTEXT=true \
  ghcr.io/hydra-db/hydradb:latest

curl -fsS http://127.0.0.1:9090/readyz && echo READY
```

`/readyz` is on the admin port and returns 200 with an empty body when the node is up. Bolt is `127.0.0.1:7687`. The username can be any non-empty string. The password is the bearer token in `.hydradb/auth-token`. `database` is the HydraDB graph id (`default` in the command above).

`configs/dbgpt-graphrag-hydradb.toml` is a copy of the GraphRAG config with the graph section pointed at HydraDB. The TuGraph block in `configs/dbgpt-graphrag.toml` is unchanged. Equivalent keys:

```toml
[rag.storage.graph]
type = "hydradb"
host = "127.0.0.1"
port = 7687
username = "hydradb"
password = "${env:HYDRADB_TOKEN}"
database = "default"
enable_summary = true
# HydraDB has no vector index. Leave this false.
enable_similarity_search = false
```

Empty config values fall back to `HYDRADB_HOST`, `HYDRADB_PORT`, `HYDRADB_USER`, `HYDRADB_TOKEN` (or `HYDRADB_PASSWORD`), and `HYDRADB_DATABASE`. A non-empty value in the file wins, same as the Neo4j store.

What does not work against HydraDB, and what the adapter does instead:

- Node ids are non-negative integers that the caller supplies. DB-GPT vertex ids are strings. The adapter hashes `(label, vid)` with blake2b and keeps 63 bits, and stores the original string on the `vid` property. Lookups use the integer. There are no secondary indexes, so a match on a string property scans.
- Edgeless nodes are written with `UNWIND $rows AS row MERGE (n {id: row.id}) SET n:Label, n.prop = row.prop`, at most 1024 rows per statement. `SET n += $map` is not accepted. Re-running a batch updates the same nodes.
- Edges are directed and have one relationship type. `relation`, `include`, and `next` are the types GraphRAG uses. A second predicate between the same pair is a second edge, keyed by an integer id derived from the predicate. Plain `CREATE` of one edge duplicates on retry; the adapter uses `MERGE`.
- There are no Bolt transactions. Each statement commits on its own.
- `CONTAINS`, `IN`, and `IS NULL` are rejected. Keyword search reads chunk text up to a limit (1000 rows unless you ask for more) and checks the substring in Python. The check is case-sensitive. A hit past that scan is missed. `STARTS WITH` is available, but it is not a substitute for a substring match.
- Embedding similarity search is not available. `enable_similarity_search` does not retrieve neighbors. Vector inputs passed to explore are skipped and a warning is logged.
- `query()` forwards Cypher as written. Text-to-Cypher output often uses syntax HydraDB rejects (`RETURN *`, undirected edges, `CONTAINS`, functions such as `type()` and `labels()`). Those calls come back as an empty graph and an error in the log.
- Community ids are whatever was stored on `_community_id`. There is no Leiden (or other) community procedure wired up here.
- `truncate` deletes the `entity`, `chunk`, and `document` labels in the configured graph. It does not drop the graph id itself.

The generated pages under `docs/docs/config-reference/graph_store/` come from `packages/dbgpt-core/src/dbgpt/util/configure/markdown.py`, which rewrites that tree. They were not regenerated for this store.

Then run the following command to start the webserver:
```bash
uv run python packages/dbgpt-app/src/dbgpt_app/dbgpt_server.py --config configs/dbgpt-graphrag.toml
```

For HydraDB, use `configs/dbgpt-graphrag-hydradb.toml` instead of `configs/dbgpt-graphrag.toml`.

Optionally, you can also use the following command to start the webserver:
uv run python packages/dbgpt-app/src/dbgpt_app/dbgpt_server.py --config configs/dbgpt-proxy-openai.toml




## See also

- [Knowledge Base Indexing Principles](/docs/design/kb_index_principles) — how a document becomes searchable (structural / knowledge-graph incl. code graph / vector / keyword indexes)
- [Agentic RAG Conversation Principles](/docs/design/agentic_rag_principles) — how a question becomes a cited answer via the agentic retrieval loop
- [RAG module reference](/docs/modules/rag)
