# Nodecode

### [Nodecode](https://nodecode.ai) 提供兼容 OpenAI 协议的 [Cyber v1](https://nodecode.ai/docs/cyber)（`nodecode-cyber-v1`）模型，支持 1M 上下文窗口、128K 最大输出、工具调用与零数据留存。

### 本节介绍如何在 DB-GPT 中配置并使用 Nodecode 模型提供商。

1. 前往 [Nodecode 文档](https://nodecode.ai/docs/cyber) 创建 API 密钥（密钥以 `sk-nc-` 开头）。
2. 将密钥配置到环境变量 `NODECODE_API_KEY`。
3. 使用 `configs/dbgpt-proxy-nodecode.toml` 启动 DB-GPT：

```bash
export NODECODE_API_KEY="sk-nc-your-api-key"
uv run dbgpt start webserver --config configs/dbgpt-proxy-nodecode.toml
```

### API 文档与模型参数

请查看 [Nodecode Cyber v1 文档](https://nodecode.ai/docs/cyber) 获取接口说明、上下文长度及参数支持信息。

### 使用 Docker 运行

请在容器启动时通过环境变量传入 `NODECODE_API_KEY`，避免将密钥写入镜像层：

```bash
docker run -it --rm \
  -e NODECODE_API_KEY="sk-nc-your-api-key" \
  -p 5670:5670 \
  dbgpt:latest \
  dbgpt start webserver --config configs/dbgpt-proxy-nodecode.toml
```
