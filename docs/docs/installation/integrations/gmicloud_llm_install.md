# GMI Cloud

### [GMI Cloud](https://www.gmicloud.ai) provides an OpenAI-compatible inference API for open-weight models including DeepSeek, Qwen, Kimi, GLM, and MiniMax.

### This section describes how to use the GMI Cloud provider with DB-GPT.

1. Create an API key in the [GMI Cloud console](https://console.gmicloud.ai).
2. Set the environment variable `GMI_API_KEY` with your key. Set `GMI_API_BASE` only if you need an endpoint other than `https://api.gmi-serving.com/v1`.
3. Start DB-GPT with `configs/dbgpt-proxy-gmicloud.toml` (if you also use RAG knowledge bases, uncomment the `[rag.storage]` and `[[models.embeddings]]` sections in that file and configure an embedding model).

### You can look up available models at [https://www.gmicloud.ai/model-library](https://www.gmicloud.ai/model-library)

### Or run DB-GPT with Docker using `docker/base/Dockerfile`:

```bash
docker build -f docker/base/Dockerfile -t dbgpt:latest .

docker run -it --rm \
  -e GMI_API_KEY="your_gmi_cloud_api_key" \
  -p 5670:5670 \
  dbgpt:latest \
  dbgpt start webserver --config configs/dbgpt-proxy-gmicloud.toml
```
