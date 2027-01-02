# HIPS

### [HIPS](https://hips.com) 是基于分布式 GPU 网络的推理市场，为对话模型和向量模型提供 OpenAI 兼容 API。

### 本节介绍如何在 DB-GPT 中使用 HIPS 提供商。

1. 在 [HIPS 控制台](https://console.hips.com/keys) 创建 API Key。
2. 将密钥设置到环境变量 `HIPS_API_KEY`。
3. 使用 `configs/dbgpt-proxy-hips.toml` 启动 DB-GPT。默认对话模型为 `deepseek-v4.1-flash`，知识库向量模型为 `qwen3-embedding-8b`。

如需使用其他模型，请设置 `LLM_MODEL_NAME` 或 `EMBEDDING_MODEL_NAME`。

### 可用模型见 [https://hips.com/inference/models](https://hips.com/inference/models)

### 或使用 `docker/base/Dockerfile` 以 Docker 方式运行 DB-GPT：

```bash
docker build -f docker/base/Dockerfile -t dbgpt:latest .

docker run -it --rm \
  -e HIPS_API_KEY="your_hips_api_key" \
  -p 5670:5670 \
  dbgpt:latest \
  dbgpt start webserver --config configs/dbgpt-proxy-hips.toml
```
