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

## Web search

Agentic Data API agents and subagents also share `web_search` and `web_fetch`.
To select the optional Context.dev search backend, set
`DBGPT_WEB_SEARCH_PROVIDER=context` and provide `CONTEXT_DEV_API_KEY` to the
backend process. A [Context.dev account and credits](https://www.context.dev/pricing)
are required. The existing default search provider stays unchanged.

Context search requests query-relevant Highlights and returns source URLs and
snippets through the existing tool output. Unavailable Highlights are labelled
as search descriptions. The native result limit defaults to 8 and is capped at
10. Invalid or partial responses fail explicitly; selecting Context does not
silently fall back to another provider on errors or empty results. `web_fetch`
keeps its existing page reader.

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
