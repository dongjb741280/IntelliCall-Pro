import os


def provider():
    name = os.getenv("INTELLICALL_LLM_PROVIDER", "anthropic").strip().lower()
    if name not in {"anthropic", "openai"}:
        raise ValueError("Unsupported INTELLICALL_LLM_PROVIDER")
    return name


def chat_model():
    return os.getenv("INTELLICALL_LLM_MODEL") or (
        "gpt-5.6-sol" if provider() == "openai" else "claude-opus-4-7-cc"
    )


def build_chat(model=None, debug=False):
    model = model or chat_model()
    if provider() == "openai":
        from langchain_openai import ChatOpenAI
        base = os.environ["INTELLICALL_GPT_BASE"].rstrip("/")
        if not base.startswith("https://") or not os.environ.get("INTELLICALL_GPT_KEY"):
            raise ValueError("Configure HTTPS GPT base and GPT key")
        return ChatOpenAI(model=model, api_key=os.environ["INTELLICALL_GPT_KEY"],
                          base_url=base if base.endswith("/v1") else base + "/v1",
                          use_responses_api=False, timeout=50 if debug else 12,
                          max_retries=0, max_tokens=1024)
    from langchain_anthropic import ChatAnthropic
    options = dict(timeout=50, max_retries=0) if debug else dict(
        temperature=0.7, thinking={"type": "disabled"})
    return ChatAnthropic(model=model, max_tokens=256, **options)
