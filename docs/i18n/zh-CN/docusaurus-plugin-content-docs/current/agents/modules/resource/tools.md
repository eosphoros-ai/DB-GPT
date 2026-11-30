# Built-in tools

DB-GPT provides a small set of built-in tools in the **Agentic Data API**.

These tools are the core execution layer for:

- loading reusable skills
- running Python analysis
- executing shell commands
- querying structured data
- rendering HTML reports

Source of truth:

- `packages/dbgpt-app/src/dbgpt_app/openapi/api_v1/agentic_data_api.py`

## Built-in tools

- [load_skill](./tools/load-skill.md)
- [code_interpreter](./tools/code-interpreter.md)
- [shell_interpreter](./tools/shell-interpreter.md)
- [sql_query](./tools/sql-query.md)
- [html_interpreter](./tools/html-interpreter.md)

## 网络搜索

Agentic Data API 智能体和子智能体共享 `web_search` 与 `web_fetch`。
如需选择可选的 Context.dev 搜索后端，请为后端进程设置
`DBGPT_WEB_SEARCH_PROVIDER=context` 和 `CONTEXT_DEV_API_KEY`。
需要 [Context.dev 账户及额度](https://www.context.dev/pricing)，原有默认搜索提供商不变。

Context 搜索默认请求与查询相关的 Highlights，并通过现有工具输出返回来源 URL 和摘要。
Highlights 不可用时会明确标注为搜索描述。原生结果数量默认为 8，最多为 10。
无效或不完整的响应会明确失败；选择 Context 后，错误或空结果不会静默回退到其他提供商。
`web_fetch` 继续使用现有网页读取器。

## Recommended execution order

### Skill-driven workflow

1. `load_skill`
2. `sql_query` or `code_interpreter`
3. `html_interpreter` for final delivery

### Structured data workflow

1. `sql_query`
2. `code_interpreter`
3. `html_interpreter`

### Shell-assisted workflow

1. `shell_interpreter`
2. `code_interpreter`
3. `html_interpreter` if the result must be rendered

## Tool selection guide

| Tool | Use it for | Avoid using it for |
|------|------------|--------------------|
| `load_skill` | Loading skill instructions and workflow definitions | Running code or shell commands |
| `code_interpreter` | Python analysis, calculations, charts, dataframe work | Shell commands or final HTML rendering |
| `shell_interpreter` | CLI commands and environment inspection | Python analysis or final report rendering |
| `sql_query` | Read-only SQL exploration | Writes, schema changes, destructive SQL |
| `html_interpreter` | Final HTML page / report rendering | Computation or shell execution |
