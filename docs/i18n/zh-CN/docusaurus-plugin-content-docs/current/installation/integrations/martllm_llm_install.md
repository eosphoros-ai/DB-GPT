# MartLLM

### [MartLLM](https://martllm.com) 通过一个兼容 OpenAI 协议的接口和一个预付费 API Key，提供 Anthropic、Google、DeepSeek、Qwen、Z.ai 等厂商的对话模型。

### 本节介绍如何在 DB-GPT 中使用 MartLLM 提供商。

1. 前往 [MartLLM](https://martllm.com/signup?ref=agent:db-gpt&next=/dashboard/keys) 注册并创建 API Key。
2. 设置环境变量 `MARTLLM_API_KEY` 为你的密钥。
3. 使用 `configs/dbgpt-proxy-martllm.toml` 配置启动 DB-GPT。可通过 `LLM_MODEL_NAME` 切换模型，例如 `anthropic/claude-sonnet-4.6` 或 `qwen/qwen3.7-max`（默认 `deepseek/deepseek-v4-flash`）。

### 可在 [https://martllm.com/models](https://martllm.com/models) 查看模型列表和各模型价格。

### 知识库（RAG）

MartLLM 只提供对话模型，因此 `configs/dbgpt-proxy-martllm.toml` 没有注册向量模型，对话可直接使用。如需建立和检索知识库，请取消该文件末尾 `[[models.embeddings]]` 的注释（本地 Hugging Face 模型），或添加 DB-GPT 支持的其他向量模型提供商。

### 或使用 `docker/base/Dockerfile` 通过 Docker 运行 DB-GPT：

```bash
docker build -f docker/base/Dockerfile -t dbgpt:latest .

docker run -it --rm \
  -e MARTLLM_API_KEY="your_martllm_api_key" \
  -p 5670:5670 \
  dbgpt:latest \
  dbgpt start webserver --config configs/dbgpt-proxy-martllm.toml
```
