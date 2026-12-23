# Rapid-MLX

Rapid-MLX runs on Apple Silicon Macs and serves models through an OpenAI-compatible API.

1. Install Rapid-MLX with `brew install rapid-mlx` or `pip install rapid-mlx` (Python 3.12 or later).
2. Start the model server.

   ```bash
   rapid-mlx serve qwen3.5-4b-4bit --port 8000
   ```

3. In the DB-GPT repository root, install the workspace (see [Quickstart](/docs/quickstart)).

   ```bash
   uv sync --all-packages \
   --extra "base" \
   --extra "proxy_openai" \
   --extra "rag" \
   --extra "storage_chromadb" \
   --extra "dbgpts"
   ```

4. Start DB-GPT with the Rapid-MLX configuration.

   ```bash
   uv run dbgpt start webserver --config configs/dbgpt-proxy-rapidmlx.toml
   ```

DB-GPT connects to `http://localhost:8000/v1` by default. Set `RAPIDMLX_API_BASE`
or `LLM_MODEL_NAME` if you use a different URL or model ID. Set `RAPIDMLX_API_KEY`
if your Rapid-MLX server requires authentication.
