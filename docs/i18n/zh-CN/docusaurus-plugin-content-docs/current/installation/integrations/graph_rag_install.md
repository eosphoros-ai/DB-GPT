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

[HydraDB](https://github.com/hydra-db/hydradb) 可以作为同一套 GraphRAG 流程的图存储。它走 Bolt,图放在对象存储里(S3 兼容桶,或本地目录)。DB-GPT 用 `graph_rag` extra 里已有的 `neo4j` Python driver 连接,不需要再装别的包。

按 HydraDB 0.6.0 README 起一个本地节点:

```bash
mkdir -p .hydradb/store .hydradb/cache
printf '%s\n' 'local-development-token-32-bytes' > .hydradb/auth-token
chmod 600 .hydradb/auth-token

docker run -d --name hydradb --user "$(id -u):$(id -g)" \
  -p 127.0.0.1:7687:7687 -p 127.0.0.1:8443:8443 -p 127.0.0.1:9090:9090 \
  -v "$PWD/.hydradb:/hydradb" \
  -e CLOUD_PROVIDER=local -e LOCAL_PATH=/hydradb/store \
  -e GRAPH_DATA_CACHE_DIR=/hydradb/cache \
  -e GRAPH_NAMESPACE=default -e GRAPH_ID=default \
  -e GRAPH_CELL_ID=cell-0 -e GRAPH_CELLS=cell-0 -e GRAPH_NODE_ID=node-0 \
  -e GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 \
  -e GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687 \
  -e GRAPH_AUTH_TOKEN_FILE=/hydradb/auth-token -e GRAPH_ALLOW_PLAINTEXT=true \
  ghcr.io/hydra-db/hydradb:0.6.0

curl -fsS http://127.0.0.1:9090/readyz && echo READY
```

`configs/dbgpt-graphrag-hydradb.toml` 把图存储指到 HydraDB:

```toml
[rag.storage.graph]
type = "hydradb"
host = "127.0.0.1"
port = 7687
username = "hydradb"
password = "${env:HYDRADB_TOKEN}"
database = "default"
enable_summary = true
enable_similarity_search = false
```

`SIMILARITY_SEARCH_ENABLED` 请保持未设置或设为 `false`。HydraDB 没有向量索引,这个开关会被忽略。知识空间名会映射到 HydraDB tenant 库 `<database>.scope1.<base64(space)>._`,避免两个空间互相 truncate。

限制:

- 节点 id 是调用方提供的非负整数。适配器把 `(label, vid)` 做成 63 bit 整数,原字符串放在 `vid` 上。
- 关键词检索按上限扫描 chunk 文本,再在 Python 里做区分大小写的子串判断。超过扫描上限的命中会漏掉。
- 不做 embedding 相似度检索。
- `truncate` 只删当前知识空间 tenant 里的 `entity`、`chunk`、`document` 标签。

复现 GraphRAG:

```bash
export HYDRADB_HOST=127.0.0.1
export HYDRADB_TOKEN=local-development-token-32-bytes
export HYDRADB_ALLOW_TRUNCATE=true
uv run pytest tests/intetration_tests/graph_store/test_hydradb_graphrag.py -s
```

这个测试里 LLM 和 embedding 是 stub。文档加载、GraphRAG 写入和检索、以及 HydraDB 是真的。

Then run the following command to start the webserver:
```bash
uv run python packages/dbgpt-app/src/dbgpt_app/dbgpt_server.py --config configs/dbgpt-graphrag.toml
```

HydraDB 用 `configs/dbgpt-graphrag-hydradb.toml`。

Optionally, you can also use the following command to start the webserver:
uv run python packages/dbgpt-app/src/dbgpt_app/dbgpt_server.py --config configs/dbgpt-proxy-openai.toml




## 参见

- [知识库索引原理](/docs/design/kb_index_principles)——一篇文档如何变得可被检索（结构 / 知识图谱含代码图谱 / 向量 / 关键词索引）
- [Agentic RAG 对话原理](/docs/design/agentic_rag_principles)——一个问题如何通过 agentic 检索循环变成带引用的回答
- [RAG 模块参考](/docs/modules/rag)
