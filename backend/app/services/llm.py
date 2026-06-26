from __future__ import annotations

"""AskNexa LLM service via local Ollama (offline CPU inference)."""

import httpx

from app.config import get_settings

settings = get_settings()


class OllamaService:
    """Communicates with local Ollama for AskNexa chat completions."""

    def __init__(self) -> None:
        self.base_url = settings.ollama_base_url.rstrip("/")

    async def generate(
        self,
        prompt: str,
        model: str | None = None,
        system: str | None = None,
        temperature: float = 0.7,
    ) -> str:
        """Generate a completion using AskNexa configured Ollama model."""
        model_name = model or settings.default_llm_model
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        try:
            async with httpx.AsyncClient(timeout=300.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/chat",
                    json={
                        "model": model_name,
                        "messages": messages,
                        "stream": False,
                        "options": {"temperature": temperature},
                    },
                )
                response.raise_for_status()
                data = response.json()
                return data.get("message", {}).get("content", "")
        except httpx.ConnectError as exc:
            raise ConnectionError(
                f"Cannot reach Ollama at {self.base_url}. "
                "Check ASKNEXA_OLLAMA_BASE_URL in .env (use http://127.0.0.1:11434) "
                "and ensure Ollama is running: systemctl status ollama"
            ) from exc

    async def list_models(self) -> list[str]:
        """List models available in local Ollama for AskNexa."""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                response.raise_for_status()
                data = response.json()
                return [m["name"] for m in data.get("models", [])]
        except Exception:
            return settings.available_llm_models

    async def health_check(self) -> bool:
        """Check if Ollama is reachable for AskNexa."""
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                return response.status_code == 200
        except Exception:
            return False


ollama_service = OllamaService()
