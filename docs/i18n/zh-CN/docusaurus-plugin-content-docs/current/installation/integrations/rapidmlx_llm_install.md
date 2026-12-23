# Rapid-MLX

Rapid-MLX 可在搭载 Apple 芯片的 Mac 上运行模型，并提供兼容 OpenAI 的 API。

1. 使用 `brew install rapid-mlx` 或 `pip install rapid-mlx` 安装 Rapid-MLX（通过 pip 安装需要 Python 3.12 或更高版本）。
2. 启动模型服务。

   ```bash
   rapid-mlx serve qwen3.5-4b-4bit --port 8000
   ```

3. 在 DB-GPT 仓库根目录安装工作区依赖（参见[快速开始](/docs/quickstart)）。

   ```bash
   uv sync --all-packages \
   --extra "base" \
   --extra "proxy_openai" \
   --extra "rag" \
   --extra "storage_chromadb" \
   --extra "dbgpts"
   ```

4. 使用 Rapid-MLX 配置启动 DB-GPT。

   ```bash
   uv run dbgpt start webserver --config configs/dbgpt-proxy-rapidmlx.toml
   ```

DB-GPT 默认连接到 `http://localhost:8000/v1`。可以通过环境变量 `RAPIDMLX_API_BASE` 指定其他 API 地址，通过 `LLM_MODEL_NAME` 指定其他模型 ID。如果 Rapid-MLX 服务需要身份验证，请设置 `RAPIDMLX_API_KEY`。
