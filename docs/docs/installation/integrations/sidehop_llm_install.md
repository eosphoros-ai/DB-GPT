# Sidehop

### [Sidehop](https://sidehop.com) provides an OpenAI-compatible API for open-weight and uncensored models including DeepSeek, Kimi, GLM, Qwen, and gpt-oss.

### This section describes how to use the Sidehop provider with DB-GPT.

1. Create an API key at [Sidehop](https://sidehop.com/dashboard/keys/).
2. Set the environment variable `SIDEHOP_API_KEY` with your key.
3. Start DB-GPT with `configs/dbgpt-proxy-sidehop.toml` (if you also use RAG knowledge bases, uncomment the `[rag.storage]` and `[[models.embeddings]]` sections in that file and configure an embedding model).

### You can look up available models at [https://sidehop.com/models/](https://sidehop.com/models/)

### Or run DB-GPT with Docker using `docker/base/Dockerfile`:

```bash
docker build -f docker/base/Dockerfile -t dbgpt:latest .

docker run -it --rm \
  -e SIDEHOP_API_KEY="your_sidehop_api_key" \
  -p 5670:5670 \
  dbgpt:latest \
  dbgpt start webserver --config configs/dbgpt-proxy-sidehop.toml
```
