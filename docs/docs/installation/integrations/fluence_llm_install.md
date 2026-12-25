# Fluence

### [Fluence](https://inference.fluence.cloud) provides an OpenAI-compatible inference API with models from many labs, including DeepSeek, Qwen, GLM, MiniMax and gpt-oss.

### This section describes how to use the Fluence provider with DB-GPT.

1. Create an API key at [inference.fluence.cloud](https://inference.fluence.cloud).
2. Set the environment variable `FLUENCE_API_KEY` with your key.
3. Start DB-GPT with `configs/dbgpt-proxy-fluence.toml` (if you also use RAG knowledge bases, uncomment the `[rag.storage]`, `[rag.storage.vector]` and `[[models.embeddings]]` sections in that file and configure an embedding model).

### You can look up available models at [https://inference.fluence.cloud/models](https://inference.fluence.cloud/models)

### Or run DB-GPT with Docker using `docker/base/Dockerfile`:

```bash
docker build -f docker/base/Dockerfile -t dbgpt:latest .

docker run -it --rm \
  -e FLUENCE_API_KEY="your_fluence_api_key" \
  -p 5670:5670 \
  dbgpt:latest \
  dbgpt start webserver --config configs/dbgpt-proxy-fluence.toml
```
