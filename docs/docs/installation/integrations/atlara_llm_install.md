# Atlara

### [Atlara](https://atlara.ai) is a local-first, OpenAI-compatible AI API. The Atlara desktop app runs open models on your own computer, and the same API at `https://api.atlara.ai/v1` serves them in the cloud: DeepSeek V4.1 Flash, DeepSeek V4 Pro, GLM 5.3, Kimi K3.1 Pro, Qwen3.5, Gemma 4, Llama 4 Maverick and Nemotron 3 Ultra, all with tool calling.

### This section describes how to use the Atlara provider with DB-GPT.

1. Sign up at [cloud.atlara.ai](https://cloud.atlara.ai) and create an API key.
2. Set the environment variable `ATLARA_API_KEY` with your key.
3. Use the `configs/dbgpt-proxy-atlara.toml` configuration when starting DB-GPT. It uses `DeepSeek-V4.1-Flash` by default; set `LLM_MODEL_NAME` to pick another model, or `auto` to let Atlara choose one for each request.

### The sample configures chat only. Knowledge-base features (indexing documents into the vector store) also need an embedding model: add a `[[models.embeddings]]` entry to the configuration.

### You can look up models, with their context windows and prices, in the public catalogue at [https://api.atlara.ai/v1/model-catalogue](https://api.atlara.ai/v1/model-catalogue). The API reference is at [https://cloud.atlara.ai/docs](https://cloud.atlara.ai/docs).

### Or you can use docker/base/Dockerfile to run DB-GPT with Atlara:

```dockerfile
# Expose the port for the web server, if you want to run it directly from the Dockerfile
EXPOSE 5670

# Set the environment variable for the Atlara API key
ENV ATLARA_API_KEY="***"

# Replace the active `CMD` line in the `Dockerfile` with this one to use Atlara:
CMD ["dbgpt", "start", "webserver", "--config", "configs/dbgpt-proxy-atlara.toml"]
```
