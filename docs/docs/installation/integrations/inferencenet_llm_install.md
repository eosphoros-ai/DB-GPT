# Inference.net

### [Inference.net](https://inference.net) provides an OpenAI-compatible inference API for open-weight models including Kimi, DeepSeek, GLM, and Schematron.

### This section describes how to use the Inference.net provider with DB-GPT.

1. Create an API key at [Inference.net](https://inference.net).
2. Set the environment variable `INFERENCE_API_KEY` with your key.
3. Start DB-GPT with `configs/dbgpt-proxy-inferencenet.toml` (if you also use RAG knowledge bases, uncomment the `[rag.storage]` and `[[models.embeddings]]` sections in that file and configure an embedding model).

### You can look up available models at [https://inference.net/models](https://inference.net/models)

### Or run DB-GPT with Docker using `docker/base/Dockerfile`:

```bash
docker build -f docker/base/Dockerfile -t dbgpt:latest .

docker run -it --rm \
  -e INFERENCE_API_KEY="your_inference_net_api_key" \
  -p 5670:5670 \
  dbgpt:latest \
  dbgpt start webserver --config configs/dbgpt-proxy-inferencenet.toml
```
