import os


def provider(config=None):
    config = config or {}
    name = str(config.get("provider") or os.getenv("INTELLICALL_LLM_PROVIDER", "anthropic")).strip().lower()
    if name not in {"anthropic", "openai"}:
        raise ValueError("Unsupported INTELLICALL_LLM_PROVIDER")
    return name


def chat_model(config=None):
    config = config or {}
    return config.get("model") or os.getenv("INTELLICALL_LLM_MODEL") or (
        "gpt-5.6-sol" if provider() == "openai" else "claude-opus-4-7-cc"
    )


def build_chat(model=None, debug=False, config=None):
    config = config or {}
    model = model or chat_model(config)
    selected_provider = provider(config)
    if selected_provider == "openai":
        from langchain_openai import ChatOpenAI
        base = str(config.get("baseUrl") or os.environ.get("INTELLICALL_GPT_BASE", "")).rstrip("/")
        key = str(config.get("apiKey") or os.environ.get("INTELLICALL_GPT_KEY", ""))
        if not base.startswith(("http://", "https://")) or not key:
            raise ValueError("Configure model base URL and API key")
        return ChatOpenAI(model=model, api_key=key,
                          base_url=base if base.endswith("/v1") else base + "/v1",
                          use_responses_api=False, timeout=50 if debug else 12,
                          max_retries=0, max_tokens=1024)
    from langchain_anthropic import ChatAnthropic
    options = dict(timeout=50, max_retries=0) if debug else dict(
        temperature=0.7, thinking={"type": "disabled"})
    return ChatAnthropic(model=model, max_tokens=256, **options)
