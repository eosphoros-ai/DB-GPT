# AssetFeed

### [AssetFeed](https://assetfeed.com/models) provides a hosted embedding model and a reranker through one API key.

### This section describes how to use the AssetFeed embedding and reranker models with DB-GPT.

1. Create an API key at [https://assetfeed.com/api-keys](https://assetfeed.com/api-keys). The free plan includes 100 credits a month. See [pricing](https://assetfeed.com/pricing).
2. Set the environment variable `ASSETFEED_API_KEY` with your key.
3. Use the `configs/dbgpt-proxy-assetfeed.toml` configuration when starting DB-GPT.

This setup uses AssetFeed for embeddings and the reranker, so the `[[models.llms]]` entry in the configuration uses an OpenAI-compatible provider. Set `OPENAI_API_KEY` (and `OPENAI_API_BASE` if needed), or replace that entry with any other LLM provider.

| Model | Endpoint | Details |
| --- | --- | --- |
| `assetfeed/assetfeed-embed-v1` | `POST https://api.assetfeed.com/api/v1/models/embeddings` | OpenAI-compatible, 1024 dimensions by default, up to 64 inputs per request. See [embeddings](https://assetfeed.com/models/embeddings). |
| `assetfeed/assetfeed-rerank-v1` | `POST https://api.assetfeed.com/api/v1/models/rerank` | Up to 100 documents per request. See [reranker](https://assetfeed.com/models/reranker). |

The embedding model is configured with the `proxy/openai` provider and the full endpoint URL in `api_url`. The reranker uses the `proxy/siliconflow` provider with `api_url` pointing to AssetFeed, because that client reads the `results[].relevance_score` response format.

Embedding and reranker requests paid for with free-plan credits may be stored for up to 24 months and used to train AssetFeed models ([inference data policy](https://assetfeed.com/inference-data-policy)).

### Or you can use docker/base/Dockerfile to run DB-GPT with AssetFeed:

```dockerfile
# Expose the port for the web server, if you want to run it directly from the Dockerfile
EXPOSE 5670

# Replace the default CMD in docker/base/Dockerfile with this line, then rebuild the image:
CMD ["dbgpt", "start", "webserver", "--config", "configs/dbgpt-proxy-assetfeed.toml"]
```

Pass the key in at run time rather than baking it into the image with `ENV`:

```bash
docker run -it --rm -e ASSETFEED_API_KEY="your-key" -e OPENAI_API_KEY="your-openai-key" -p 5670:5670 dbgpt:latest
```
