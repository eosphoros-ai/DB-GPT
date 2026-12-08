# Inference.net

### [Inference.net](https://inference.net) provides an OpenAI-compatible inference API for open-weight models including Kimi, DeepSeek, GLM, and Schematron.

### This section describes how to use the Inference.net provider with DB-GPT.

1. Create an API key at [Inference.net](https://inference.net).
2. Set the environment variable `INFERENCE_API_KEY` with your key.
3. Use the `configs/dbgpt-proxy-inferencenet.toml` configuration when starting DB-GPT.

### You can look up available models at [https://inference.net/models](https://inference.net/models)

### Or run DB-GPT with Docker using `docker/base/Dockerfile`:

```dockerfile
# Expose the port for the web server
EXPOSE 5670

# Set the environment variable for the Inference.net API key
ENV INFERENCE_API_KEY="***"

# Start DB-GPT with the Inference.net proxy config
CMD ["dbgpt", "start", "webserver", "--config", "configs/dbgpt-proxy-inferencenet.toml"]
```
