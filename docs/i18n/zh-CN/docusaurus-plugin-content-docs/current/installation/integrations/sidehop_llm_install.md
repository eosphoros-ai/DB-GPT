# Sidehop

### [Sidehop](https://sidehop.com) 提供兼容 OpenAI 协议的 API，支持 DeepSeek、Kimi、GLM、Qwen、gpt-oss 等开源权重模型及无审查模型。

### 本节介绍如何在 DB-GPT 中使用 Sidehop 提供商。

1. 前往 [Sidehop](https://sidehop.com/dashboard/keys/) 创建 API Key。
2. 设置环境变量 `SIDEHOP_API_KEY` 为你的密钥。
3. 使用 `configs/dbgpt-proxy-sidehop.toml` 配置启动 DB-GPT（如需启用 RAG 知识库，请取消该文件中 `[rag.storage]` 和 `[[models.embeddings]]` 的注释并配置向量模型）。

### 可在 [https://sidehop.com/models/](https://sidehop.com/models/) 查看可用模型列表。

### 或使用 `docker/base/Dockerfile` 通过 Docker 运行 DB-GPT：

```bash
docker build -f docker/base/Dockerfile -t dbgpt:latest .

docker run -it --rm \
  -e SIDEHOP_API_KEY="your_sidehop_api_key" \
  -p 5670:5670 \
  dbgpt:latest \
  dbgpt start webserver --config configs/dbgpt-proxy-sidehop.toml
```
