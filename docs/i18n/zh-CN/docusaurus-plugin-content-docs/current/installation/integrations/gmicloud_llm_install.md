# GMI Cloud

### [GMI Cloud](https://www.gmicloud.ai) 提供兼容 OpenAI 协议的推理 API，支持 DeepSeek、Qwen、Kimi、GLM、MiniMax 等开源权重模型。

### 本节介绍如何在 DB-GPT 中使用 GMI Cloud 提供商。

1. 前往 [GMI Cloud 控制台](https://console.gmicloud.ai) 创建 API Key。
2. 设置环境变量 `GMI_API_KEY` 为你的密钥。仅当需要使用 `https://api.gmi-serving.com/v1` 以外的地址时，才需设置 `GMI_API_BASE`。
3. 使用 `configs/dbgpt-proxy-gmicloud.toml` 配置启动 DB-GPT（如需启用 RAG 知识库，请取消该文件中 `[rag.storage]` 和 `[[models.embeddings]]` 的注释并配置向量模型）。

### 可在 [https://www.gmicloud.ai/model-library](https://www.gmicloud.ai/model-library) 查看可用模型列表。

### 或使用 `docker/base/Dockerfile` 通过 Docker 运行 DB-GPT：

```bash
docker build -f docker/base/Dockerfile -t dbgpt:latest .

docker run -it --rm \
  -e GMI_API_KEY="your_gmi_cloud_api_key" \
  -p 5670:5670 \
  dbgpt:latest \
  dbgpt start webserver --config configs/dbgpt-proxy-gmicloud.toml
```
