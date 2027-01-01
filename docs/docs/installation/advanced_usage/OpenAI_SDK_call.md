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

Use the full `id` returned by the list as the chat request's `model`. For example,
`proxy/xm4/DeepSeek-V4.1-Flash-1214` and `custom/team/DeepSeek-V4.1-Flash-1214`
select different providers. Replicas of the same provider and model share one
entry. A legacy name works when it identifies a single deployment. If several
providers serve that name, choose one of the returned IDs.

The DB-GPT web server also exposes `GET /api/v1/model/types` for a list of LLM
IDs. Add `?details=true` to get `id`, `model`, `provider` and `provider_name` for
each entry. Use the provider's display name and the original model name in the
selector and save the ID for subsequent requests.

### Two OpenAI-compatible gateways serving the same model

Set an optional `provider_name` to display `Gateway A/DeepSeek-V4.1-Flash-1214`
in the selector. An unnamed OpenAI-compatible model appears without a prefix.
When two entries would look identical, DB-GPT adds the gateway host and, if
needed, a number.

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

DB-GPT derives the routing ID from the adapter and normalized endpoint.
Renaming a gateway or rotating its API key preserves the ID. Changing the
endpoint changes it. For a planned endpoint migration or multiple accounts
at the same endpoint, you can assign a stable, distinct `provider_id` in TOML
before first use. Custom providers created in the UI keep their stored IDs.
Each gateway receives the original model name.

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
