# Anubis Router

### [Anubis Router](https://anubisrouter.com) provides an OpenAI-compatible API endpoint for chat completions and model listing.

### This section describes how to use the Anubis Router provider with DB-GPT.

1. Create an API key at [Anubis Router](https://anubisrouter.com/console/keys).
2. Set the environment variable `ANUBIS_ROUTER_API_KEY` with your key.
3. Start DB-GPT with `configs/dbgpt-proxy-anubisrouter.toml` (if you also use RAG knowledge bases, uncomment the `[rag.storage]` and `[[models.embeddings]]` sections in that file and configure an embedding model).

### The default model is `anthropic/claude-sonnet-5.5`. You can look up available models at [https://api.anubisrouter.com/v1/models](https://api.anubisrouter.com/v1/models)

### Or run DB-GPT with Docker using `docker/base/Dockerfile`:

```bash
docker build -f docker/base/Dockerfile -t dbgpt:latest .

docker run -it --rm \
  -e ANUBIS_ROUTER_API_KEY="your_anubis_router_api_key" \
  -p 5670:5670 \
  dbgpt:latest \
  dbgpt start webserver --config configs/dbgpt-proxy-anubisrouter.toml
```
