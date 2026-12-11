# Morse

### [Morse](https://trymorse.ai/inference) serves open-weight models including DeepSeek, GLM, Qwen and Kimi behind a single OpenAI-compatible endpoint and API key, with zero data retention on every model.

### This section describes how to use the Morse provider with DB-GPT.

1. Sign up at the [Morse console](https://console.trymorse.ai) and generate an API key.
2. Set the environment variable `MORSE_API_KEY` with your key.
3. Use the `configs/dbgpt-proxy-morse.toml` configuration when starting DB-GPT.

### You can look up models at [https://trymorse.ai/inference/models](https://trymorse.ai/inference/models)

### Or you can use docker/base/Dockerfile to run DB-GPT with Morse:

```dockerfile
# Expose the port for the web server, if you want to run it directly from the Dockerfile
EXPOSE 5670

# Set the environment variable for the Morse API key
ENV MORSE_API_KEY="***"

# Replace the existing CMD line at the end of the `Dockerfile` with this one to use Morse:
CMD ["dbgpt", "start", "webserver", "--config", "configs/dbgpt-proxy-morse.toml"]
```
