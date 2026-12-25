# Anubis Router

### [Anubis Router](https://anubisrouter.com) 提供兼容 OpenAI 协议的 API 端点，支持对话补全和模型列表。

### 本节介绍如何在 DB-GPT 中使用 Anubis Router 提供商。

1. 前往 [Anubis Router](https://anubisrouter.com/console/keys) 创建 API Key。
2. 设置环境变量 `ANUBIS_ROUTER_API_KEY` 为你的密钥。
3. 使用 `configs/dbgpt-proxy-anubisrouter.toml` 配置启动 DB-GPT（如需启用 RAG 知识库，请取消该文件中 `[rag.storage]` 和 `[[models.embeddings]]` 的注释并配置向量模型）。

### 默认模型为 `anthropic/claude-sonnet-5.5`。可在 [https://api.anubisrouter.com/v1/models](https://api.anubisrouter.com/v1/models) 查看可用模型列表。

### 或使用 `docker/base/Dockerfile` 通过 Docker 运行 DB-GPT：

```bash
docker build -f docker/base/Dockerfile -t dbgpt:latest .

docker run -it --rm \
  -e ANUBIS_ROUTER_API_KEY="your_anubis_router_api_key" \
  -p 5670:5670 \
  dbgpt:latest \
  dbgpt start webserver --config configs/dbgpt-proxy-anubisrouter.toml
```
