# Optional Qwen / local language-model setup

CARE ECG inference and deterministic reports do not need a language model. Qwen adds evidence-linked report explanation and dialogue; it does not supply or replace the CARE checkpoint. This repository contains no Qwen weights and does not download model files automatically.

## Option 1: Ollama

Install Ollama separately, obtain a Qwen3 model supported by your hardware, and start its local service. For example, if the `qwen3:8b` tag is available in your Ollama installation:

```bash
ollama pull qwen3:8b
ollama serve
```

Ollama may already run in the background; do not start a second service on the same port. Create `CAREagent/config.local.json`:

```json
{
  "llm": {
    "enabled": true,
    "provider": "ollama",
    "base_url": "http://127.0.0.1:11434",
    "model": "qwen3:8b",
    "timeout_seconds": 90
  }
}
```

Use the exact installed model name (`ollama list`). Model downloads are separate from this source release and remain subject to the provider's license. A local model has no per-request API charge, but uses the operator's hardware and electricity.

## Option 2: LM Studio, vLLM or another local OpenAI-compatible server

Start your own server and configure its real model identifier:

```json
{
  "llm": {
    "enabled": true,
    "provider": "openai_compatible",
    "base_url": "http://127.0.0.1:1234/v1",
    "model": "your-loaded-model-id",
    "api_key_env": "CAREAGENT_LLM_API_KEY",
    "timeout_seconds": 90
  }
}
```

If this local service requires a token, set `CAREAGENT_LLM_API_KEY` in the server's environment. Never commit a real token to JSON, README or Git. The current connector accepts localhost and explicit private/loopback IP addresses, not public cloud endpoints. Merely supplying an API key does not enable a public cloud integration or multi-user key management.

## Option 3: existing local Transformers Qwen3-8B files

The retained adapter is `CAREagent/local_qwen_server.py`. It requires a CUDA GPU with enough available memory; it is not a quantization or CPU-serving adapter. Obtain the model separately, then:

```powershell
python -m pip install -e '.[qwen]'
$env:CAREAGENT_QWEN_PATH = 'D:/models/Qwen3-8B'
python CAREagent/local_qwen_server.py
```

The adapter loads local files only, uses bfloat16, disables thinking in the chat template, and listens on http://127.0.0.1:8766/v1 . Configure `provider` as `openai_compatible`, `base_url` as that address and `model` as `Qwen3-8B`. Keep it running in a separate terminal while using CAREagent. An Ollama quantized model may be more practical for smaller hardware.

## Enable or disable

Refresh the web application after editing configuration. AI report/chat controls become available when configured; deterministic reports remain available if the model is absent or a request fails. To disable, set `"enabled": false` or remove the local config. `config.local.json` and model directories are ignored by Git. No public or shared API key is bundled.
