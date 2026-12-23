# MartLLM

### [MartLLM](https://martllm.com) 通过一个兼容 OpenAI 协议的接口和一个预付费 API Key，提供 Anthropic、Google、DeepSeek、Qwen、Z.ai 等厂商的对话模型。

### 本节介绍如何在 DB-GPT 中使用 MartLLM 提供商。

1. 前往 [MartLLM](https://martllm.com/signup?ref=agent:db-gpt&next=/dashboard/keys) 注册并创建 API Key。
2. 设置环境变量 `MARTLLM_API_KEY` 为你的密钥。
3. 使用 `configs/dbgpt-proxy-martllm.toml` 配置启动 DB-GPT。可通过 `LLM_MODEL_NAME` 切换模型，例如 `anthropic/claude-sonnet-4.6` 或 `qwen/qwen3.7-max`（默认 `deepseek/deepseek-v4-flash`）。

### 可在 [https://martllm.com/models](https://martllm.com/models) 查看模型列表和各模型价格。

### 知识库（RAG）

MartLLM 只提供对话模型，因此 `configs/dbgpt-proxy-martllm.toml` 没有注册向量模型，对话可直接使用。如需建立和检索知识库，请取消该文件末尾 `[[models.embeddings]]` 的注释（本地 Hugging Face 模型），或添加 DB-GPT 支持的其他向量模型提供商。Hugging Face 向量模型还需要安装 `hf` 扩展（没有 GPU 的机器再加 `cpu`），与[快速开始](../../quickstart.md)相同：

```bash
uv sync --all-packages \
--extra "base" \
--extra "proxy_openai" \
--extra "rag" \
--extra "storage_chromadb" \
--extra "dbgpts" \
--extra "hf" \
--extra "cpu"
```

只填写 `name` 和 `provider` 时，模型会在首次启动时从 Hugging Face 模型库下载。只有在模型已下载到对应目录后，才取消 `path` 的注释。

### 或使用 `docker/base/Dockerfile` 通过 Docker 运行 DB-GPT：

运行时通过环境变量传入密钥，不会写入镜像。两个挂载目录用于在容器被替换后保留 SQLite 元数据和 Chroma 索引（配置中的 `pilot/meta_data` 和 `pilot/data`）：

```bash
docker build -f docker/base/Dockerfile -t dbgpt:latest .

docker run -it --rm \
  -e MARTLLM_API_KEY="your_martllm_api_key" \
  -p 5670:5670 \
  -v "$(pwd)/pilot/meta_data:/app/pilot/meta_data" \
  -v "$(pwd)/pilot/data:/app/pilot/data" \
  dbgpt:latest \
  dbgpt start webserver --config configs/dbgpt-proxy-martllm.toml
```
