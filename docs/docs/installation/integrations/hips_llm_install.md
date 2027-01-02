# HIPS

### [HIPS](https://hips.com) is an inference marketplace on a distributed GPU network, with an OpenAI-compatible API for chat and embedding models.

### This section describes how to use the HIPS provider with DB-GPT.

1. Create an API key in the [HIPS Console](https://console.hips.com/keys).
2. Set the environment variable `HIPS_API_KEY` with your key.
3. Start DB-GPT with `configs/dbgpt-proxy-hips.toml`. It uses `deepseek-v4.1-flash` for chat and `qwen3-embedding-8b` for knowledge bases.

Set `LLM_MODEL_NAME` or `EMBEDDING_MODEL_NAME` to use other models.

### You can look up available models at [https://hips.com/inference/models](https://hips.com/inference/models)

### Or run DB-GPT with Docker using `docker/base/Dockerfile`:

```bash
docker build -f docker/base/Dockerfile -t dbgpt:latest .

docker run -it --rm \
  -e HIPS_API_KEY="your_hips_api_key" \
  -p 5670:5670 \
  dbgpt:latest \
  dbgpt start webserver --config configs/dbgpt-proxy-hips.toml
```
