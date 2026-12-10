# Nodecode

### [Nodecode](https://nodecode.ai) serves [Cyber v1](https://nodecode.ai/docs/cyber) (`nodecode-cyber-v1`), an OpenAI-compatible LLM with a 1M token context window, 128K max output, tool calling, and zero data retention.

### This section describes how to use the Nodecode provider with DB-GPT.

1. Create an API key at [Nodecode](https://nodecode.ai/docs/cyber) (keys start with `sk-nc-`).
2. Set the environment variable `NODECODE_API_KEY` with your key.
3. Start DB-GPT with `configs/dbgpt-proxy-nodecode.toml`:

```bash
export NODECODE_API_KEY="sk-nc-your-api-key"
uv run dbgpt start webserver --config configs/dbgpt-proxy-nodecode.toml
```

### API reference and models

See the [Nodecode Cyber v1 documentation](https://nodecode.ai/docs/cyber) for endpoint details, model limits, and supported parameters.

### Running with Docker

Pass `NODECODE_API_KEY` at runtime rather than baking it into an image layer:

```bash
docker run -it --rm \
  -e NODECODE_API_KEY="sk-nc-your-api-key" \
  -p 5670:5670 \
  dbgpt:latest \
  dbgpt start webserver --config configs/dbgpt-proxy-nodecode.toml
```
