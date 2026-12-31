# OpenAI SDK Calls Local Multi-model
The call of multi-model services is compatible with the OpenAI interface, and the models deployed in DB-GPT can be directly called through the OpenAI SDK. 

:::info note

⚠️ Before using this project, you must first deploy the model service, which can be deployed through the [cluster deployment tutorial](../model_service/cluster.md).
:::


## Start apiserver

After deploying the model service, you need to start the API Server. By default, the model API Server uses port `8100` to start.
```bash
dbgpt start apiserver --controller_addr http://127.0.0.1:8000 --api_keys EMPTY

```


## Verify

### cURL validation
After the apiserver is started, the service call can be verified. First, let's look at verification through curl.


:::tip
List models
:::
```bash
curl http://127.0.0.1:8100/api/v1/models \
-H "Authorization: Bearer EMPTY" \
-H "Content-Type: application/json"
```

调用聊天接口时，将模型列表返回的完整 `id` 传给 `model`。例如，
`proxy/xm4/DeepSeek-V4.1-Flash-1214` 和 `custom/team/DeepSeek-V4.1-Flash-1214`
指向不同的供应商。同一供应商的同一模型有多个实例时，列表只显示一项。
旧版模型名能唯一匹配时仍可使用，遇到重名时须选择完整 ID。

DB-GPT Web 服务的 `GET /api/v1/model/types` 返回可用的大语言模型 ID 列表。
加上 `?details=true` 后，每项包含 `id`、`model`、`provider` 和 `provider_name`。
前端用供应商显示名和原始模型名展示选项，保存并提交完整 ID。

### 两个兼容 OpenAI 的网关提供同名模型

可选的 `provider_name` 决定下拉框中的前缀，例如 `Gateway A/DeepSeek-V4.1-Flash-1214`。
未命名的 `proxy/openai` 默认只显示模型名。两个选项显示相同时，系统会加上网关主机名，
主机名也相同时再加序号。

```toml
[[models.llms]]
name = "DeepSeek-V4.1-Flash-1214"
provider = "proxy/openai"
provider_name = "Gateway A"
api_base = "https://a.example.com/v1"
api_key = "${env:GATEWAY_A_KEY}"

[[models.llms]]
name = "DeepSeek-V4.1-Flash-1214"
provider = "proxy/openai"
provider_name = "Gateway B"
api_base = "https://b.example.com/v1"
api_key = "${env:GATEWAY_B_KEY}"
```

DB-GPT 根据适配器和规范化后的网关地址生成路由 ID。改名或轮换密钥不会改变 ID，
更换网关地址会改变 ID。需要保留地址迁移前后的 ID，或同一地址接入多个账号时，
可以在首次使用前为各网关指定不同的固定 `provider_id`。页面创建的自定义供应商沿用
首次保存的 ID。向上游发起请求时仍使用原始模型名。

:::tip
Chat
:::
```bash
curl http://127.0.0.1:8100/api/v1/chat/completions \
-H "Authorization: Bearer EMPTY" \
-H "Content-Type: application/json" \
-d '{
  "model": "Qwen/Qwen2.5-Coder-32B-Instruct", 
  "messages": [{"role": "user", "content": "hello"}]
}'
```

:::tip
Stream Chat
:::
```bash
curl http://127.0.0.1:8100/api/v1/chat/completions \
-H "Authorization: Bearer EMPTY" \
-H "Content-Type: application/json" \
-d '{
  "model": "Qwen/Qwen2.5-Coder-32B-Instruct", 
  "stream": true,
  "messages": [{"role": "user", "content": "hello"}]
}'
```


:::tip
Embedding 
:::
```bash
curl http://127.0.0.1:8100/api/v1/embeddings \
-H "Authorization: Bearer EMPTY" \
-H "Content-Type: application/json" \
-d '{
    "model": "BAAI/bge-large-zh-v1.5",
    "input": "Hello world!"
}'
```


## Verify via OpenAI SDK

```bash
import openai
model = "Qwen/Qwen2.5-Coder-32B-Instruct"

client = openai.OpenAI(
  api_key="EMPTY",
  base_url="http://127.0.0.1:8100/api/v1",
)
completion = client.chat.completions.create(
  model=model,
  messages=[{"role": "user", "content": "hello"}]
)
# print the completion
print(completion.choices[0].message.content)
```

## (Experimental) Rerank Open API

The rerank API is an experimental feature that can be used to rerank the candidate list. 

1. Use cURL to verify the rerank API.
```bash
curl http://127.0.0.1:8100/api/v1/beta/relevance \
-H "Authorization: Bearer EMPTY" \
-H "Content-Type: application/json" \
-d '{
    "model": "bge-reranker-base",
    "query": "what is awel talk about?",
    "documents": [
      "Agentic Workflow Expression Language(AWEL) is a set of intelligent agent workflow expression language specially designed for large model application development.",
      "Autonomous agents have long been a research focus in academic and industry communities",
      "AWEL is divided into three levels in deign, namely the operator layer, AgentFream layer and DSL layer.",
      "Elon musk is a famous entrepreneur and inventor, he is the founder of SpaceX and Tesla."
    ]
}'
```

2. Use python to verify the rerank API.
```python
from dbgpt.rag.embedding import OpenAPIRerankEmbeddings

rerank = OpenAPIRerankEmbeddings(api_key="EMPTY", model_name="bge-reranker-base")
rerank.predict(
    query="what is awel talk about?", 
    candidates=[
        "Agentic Workflow Expression Language(AWEL) is a set of intelligent agent workflow expression language specially designed for large model application development.",
        "Autonomous agents have long been a research focus in academic and industry communities",
        "AWEL is divided into three levels in deign, namely the operator layer, AgentFream layer and DSL layer.",
        "Elon musk is a famous entrepreneur and inventor, he is the founder of SpaceX and Tesla."
    ]
)
```

The output is as follows:
```bash
[
 0.9685816764831543,
 3.7338297261158004e-05,
 0.03692878410220146,
 3.73825132555794e-05
]
```
