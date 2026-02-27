# LiteLLM Proxy Integration Guide

Through LiteLLM Proxy, you can unify routing of Gemini, DeepSeek, Claude and other models behind a single OpenAI-compatible interface, with automatic handling of Reasoning model (Gemini 3, etc.) `thought_signature` passthrough, avoiding 400 errors in multi-turn tool calls.

## Use Cases

- Use multiple models simultaneously, switching via a single Base URL
- Access Reasoning models like Gemini 3 via proxy to avoid 400 errors
- Centrally manage various vendor API Keys during local development

## Installation

```bash
pip install 'litellm[proxy]'
```

Or use Docker:

```bash
docker run -p 4000:4000 ghcr.io/berriai/litellm:main-latest --config /path/to/litellm_config.yaml
```

## Configuration & Startup

1. Copy the example configuration to the project root:

   ```bash
   cp litellm_config.yaml.example litellm_config.yaml
   ```

2. Edit `litellm_config.yaml`, fill in the environment variable names corresponding to each vendor's API Key (e.g., `os.environ/GEMINI_API_KEY`), and ensure these environment variables are set when starting LiteLLM.

3. Start LiteLLM Proxy:

   ```bash
   litellm --config litellm_config.yaml
   ```

   Listens on `http://localhost:4000` by default.

## Project-side .env Configuration

Configure the following variables in the project `.env` to access models through LiteLLM Proxy:

```bash
# [Option 5] Using LiteLLM Proxy
OPENAI_BASE_URL=http://localhost:4000/v1
OPENAI_API_KEY=sk-litellm-proxy-local   # 22 characters, meets project validation (>=8); can use this value without authentication
OPENAI_MODEL=gemini/gemini-3-pro-preview
```

### Critical Warning

**You must clear or comment out the following variables**, otherwise the system will prioritize the native SDK and bypass LiteLLM Proxy:

- `AIHUBMIX_KEY` -- If configured, `openai_base_url` will default to aihubmix, overriding LiteLLM
- `GEMINI_API_KEY` -- If configured, `LLMToolAdapter` will prioritize the Gemini native SDK
- `ANTHROPIC_API_KEY` -- If configured, will prioritize the Anthropic native SDK

The system Provider priority is: **Gemini > Anthropic > OpenAI-compatible**. When using LiteLLM Proxy, only keep `OPENAI_BASE_URL` + `OPENAI_API_KEY` + `OPENAI_MODEL` to ensure requests go through the `_call_openai` path.

## Model Name Format

LiteLLM uses the `{provider}/{model}` format, for example:

| Model           | OPENAI_MODEL Value              |
|----------------|-----------------------------|
| Gemini 3 Pro   | `gemini/gemini-3-pro-preview` |
| Gemini 3 Flash | `gemini/gemini-3-flash-preview` |
| DeepSeek Chat  | `deepseek/deepseek-chat`     |
| DeepSeek R1    | `deepseek/deepseek-r1`       |
| OpenAI GPT-4o  | `openai/gpt-4o`             |

The `model_name` in `litellm_config.yaml` must match `OPENAI_MODEL` in `.env`.

## OPENAI_API_KEY Notes

- The project requires API Key length `>= 8` (meets LiteLLM's common short Keys for local development)
- No-authentication mode: Use `sk-litellm-proxy-local` (22 characters)
- With-authentication mode: Set `master_key` in LiteLLM configuration, fill that value as `OPENAI_API_KEY` in the project `.env`

## FAQ

### Port Conflict

If the default port 4000 is occupied, specify an alternative:

```bash
litellm --config litellm_config.yaml --port 4001
```

Update `OPENAI_BASE_URL` in the project `.env` accordingly to `http://localhost:4001/v1`.

### 400 Error (Multi-turn Tool Calls)

If 400 errors persist, verify:

1. The project has the Agent Reasoning 400 fix applied (`thought_signature` passthrough)
2. `litellm_settings.drop_params: true` is set in `litellm_config.yaml`
3. Native keys like `GEMINI_API_KEY` are not configured simultaneously, otherwise requests won't go through LiteLLM

### Networking & Docker

When LiteLLM and the project are on the same machine, use `localhost`; if LiteLLM is in Docker and the project is on the host, use `http://localhost:4000/v1`; if the project is also in Docker, use `http://host.docker.internal:4000/v1` or the Docker network service name.
