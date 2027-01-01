# Inference.net

### [Inference.net](https://inference.net) 提供兼容 OpenAI 协议的推理 API，支持 Kimi、DeepSeek、GLM、Schematron 等开源权重模型。

### 本节介绍如何在 DB-GPT 中使用 Inference.net 提供商。

1. 前往 [Inference.net](https://inference.net) 创建 API Key。
2. 设置环境变量 `INFERENCE_API_KEY` 为你的密钥。
3. 使用 `configs/dbgpt-proxy-inferencenet.toml` 配置启动 DB-GPT（如需启用 RAG 知识库，请取消该文件中 `[rag.storage]` 和 `[[models.embeddings]]` 的注释并配置向量模型）。

### 可在 [https://inference.net/models](https://inference.net/models) 查看可用模型列表。

### 或使用 `docker/base/Dockerfile` 通过 Docker 运行 DB-GPT：

```bash
docker build -f docker/base/Dockerfile -t dbgpt:latest .

docker run -it --rm \
  -e INFERENCE_API_KEY="your_inference_net_api_key" \
  -p 5670:5670 \
  dbgpt:latest \
  dbgpt start webserver --config configs/dbgpt-proxy-inferencenet.toml
```
