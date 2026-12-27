from __future__ import annotations

import re

import httpx

from app.core.config import get_settings

THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


class LLMError(RuntimeError):
    pass


def _clean_model_text(text: str) -> str:
    text = THINK_RE.sub("", text or "")
    return text.strip()


def generate_answer(system_prompt: str, user_prompt: str) -> str:
    settings = get_settings()
    provider = settings.llm_provider.lower().strip()
    if provider == "gemini":
        return _gemini(system_prompt, user_prompt)
    if provider == "openai":
        return _openai(system_prompt, user_prompt)
    if provider == "ollama":
        return _ollama(system_prompt, user_prompt)
    raise LLMError(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")


def _gemini(system_prompt: str, user_prompt: str) -> str:
    settings = get_settings()
    if not settings.llm_api_key:
        raise LLMError("LLM_API_KEY is required for Gemini.")
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.llm_model}:generateContent"
    )
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 800},
    }
    try:
        with httpx.Client(timeout=180.0) as client:
            response = client.post(url, params={"key": settings.llm_api_key}, json=payload)
    except httpx.TimeoutException as exc:
        raise LLMError("Gemini request timed out.") from exc
    except httpx.HTTPError as exc:
        raise LLMError(f"Gemini request failed: {exc}") from exc
    if response.status_code >= 400:
        raise LLMError(f"Gemini request failed: {response.status_code} {response.text[:300]}")
    data = response.json()
    try:
        parts = data["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError("Gemini returned an unexpected response.") from exc
    texts = [
        part.get("text", "")
        for part in parts
        if isinstance(part, dict) and part.get("text") and not part.get("thought")
    ]
    text = "\n".join(texts).strip()
    if not text:
        raise LLMError("Gemini returned an empty response.")
    return _clean_model_text(text)


def _openai(system_prompt: str, user_prompt: str) -> str:
    settings = get_settings()
    if not settings.llm_api_key:
        raise LLMError("LLM_API_KEY is required for OpenAI.")
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.llm_model,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    with httpx.Client(timeout=60.0) as client:
        response = client.post(
            "https://api.openai.com/v1/chat/completions",
            headers=headers,
            json=payload,
        )
    if response.status_code >= 400:
        raise LLMError(f"OpenAI request failed: {response.status_code} {response.text[:300]}")
    data = response.json()
    try:
        text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError) as exc:
        raise LLMError("OpenAI returned an unexpected response.") from exc
    return _clean_model_text(text)


def _ollama(system_prompt: str, user_prompt: str) -> str:
    settings = get_settings()
    payload = {
        "model": settings.llm_model,
        "stream": False,
        "think": False,
        "options": {"temperature": 0.1, "num_predict": 400},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    url = settings.ollama_base_url.rstrip("/") + "/api/chat"
    try:
        with httpx.Client(timeout=240.0) as client:
            response = client.post(url, json=payload)
    except httpx.HTTPError as exc:
        raise LLMError(f"Ollama is not reachable at {settings.ollama_base_url}.") from exc
    if response.status_code >= 400:
        raise LLMError(f"Ollama request failed: {response.status_code} {response.text[:300]}")
    data = response.json()
    text = data.get("message", {}).get("content", "")
    if not text:
        raise LLMError("Ollama returned an empty response.")
    return _clean_model_text(text)
