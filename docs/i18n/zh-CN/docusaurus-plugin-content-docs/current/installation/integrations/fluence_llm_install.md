# Fluence

### [Fluence](https://inference.fluence.cloud) 提供兼容 OpenAI 协议的推理 API，支持来自多家实验室的模型，包括 DeepSeek、Qwen、GLM、MiniMax 和 gpt-oss。

### 本节介绍如何在 DB-GPT 中使用 Fluence 提供商。

1. 前往 [Fluence](https://inference.fluence.cloud) 创建 API Key。
2. 设置环境变量 `FLUENCE_API_KEY` 为你的密钥。
3. 使用 `configs/dbgpt-proxy-fluence.toml` 配置启动 DB-GPT（如需启用 RAG 知识库，请取消该文件中 `[rag.storage]`、`[rag.storage.vector]` 和 `[[models.embeddings]]` 的注释并配置向量模型）。

### 可在 [https://inference.fluence.cloud/models](https://inference.fluence.cloud/models) 查看可用模型列表。

### 或使用 `docker/base/Dockerfile` 通过 Docker 运行 DB-GPT：

```bash
docker build -f docker/base/Dockerfile -t dbgpt:latest .

docker run -it --rm \
  -e FLUENCE_API_KEY="your_fluence_api_key" \
  -p 5670:5670 \
  dbgpt:latest \
  dbgpt start webserver --config configs/dbgpt-proxy-fluence.toml
```
