# LLMs

In the new version, the location of model management has moved to **Application Management** Under the panel, other functional modules remain unchanged


<p align="center">
  <img src={'/img/app/llms_v0.6.jpg'} width="800px" />
</p>


For the use of multi-model management, please refer to the following documents.

- [Multi-Model Management](../application/advanced_tutorial/smmf.md)
- [Model Service deployment](../installation/model_service/)
- [Introduction to the principles of multi-model management](../modules/smmf.md)

## OpenAI-compatible proxy providers

DB-GPT includes ready-made configurations for OpenAI-compatible proxy providers under `configs/`:

- **Anubis Router** — use `configs/dbgpt-proxy-anubisrouter.toml` (provider `proxy/anubisrouter`, default `api_base = "https://api.anubisrouter.com/v1"`), set the `ANUBIS_ROUTER_API_KEY` environment variable, and select a model such as `anthropic/claude-sonnet-5.5` (see [Anubis Router](../installation/integrations/anubisrouter_llm_install.md)).
