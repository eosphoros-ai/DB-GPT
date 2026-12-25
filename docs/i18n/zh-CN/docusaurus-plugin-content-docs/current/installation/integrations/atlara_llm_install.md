# Atlara

### [Atlara](https://atlara.ai) 是一个本地优先、兼容 OpenAI 的 AI API。Atlara 桌面应用在你自己的电脑上运行开源模型，同一个 API `https://api.atlara.ai/v1` 也在云端提供这些模型：DeepSeek V4.1 Flash、DeepSeek V4 Pro、GLM 5.3、Kimi K3.1 Pro、Qwen3.5、Gemma 4、Llama 4 Maverick 和 Nemotron 3 Ultra，均支持工具调用。

### 本节介绍如何在 DB-GPT 中使用 Atlara 提供商。

1. 在 [cloud.atlara.ai](https://cloud.atlara.ai) 注册并创建 API 密钥。
2. 将你的密钥设置为环境变量 `ATLARA_API_KEY`。
3. 启动 DB-GPT 时使用 `configs/dbgpt-proxy-atlara.toml` 配置。默认模型为 `DeepSeek-V4.1-Flash`；设置 `LLM_MODEL_NAME` 可选择其他模型，设置为 `auto` 则由 Atlara 为每个请求选择模型。

### 该示例配置只包含对话模型。知识库功能（将文档索引到向量库）还需要一个嵌入模型，请在配置中添加 `[[models.embeddings]]` 条目。

### 你可以在公开目录 [https://api.atlara.ai/v1/model-catalogue](https://api.atlara.ai/v1/model-catalogue) 中查看模型及其上下文窗口和价格。API 参考文档位于 [https://cloud.atlara.ai/docs](https://cloud.atlara.ai/docs)。

### 也可以使用 docker/base/Dockerfile 运行接入 Atlara 的 DB-GPT：

```dockerfile
# 如果要直接通过 Dockerfile 运行，请开放 Web 服务端口
EXPOSE 5670

# 设置 Atlara API 密钥环境变量
ENV ATLARA_API_KEY="***"

# 将 `Dockerfile` 中当前生效的 `CMD` 替换为下面这一行即可使用 Atlara：
CMD ["dbgpt", "start", "webserver", "--config", "configs/dbgpt-proxy-atlara.toml"]
```
