import time
import logging

from google import genai
from google.genai import types


class GeminiClient:
    """Wrapper autour de l'API Gemini avec retry automatique sur les erreurs transitoires."""

    DEFAULT_MAX_RETRIES = 5

    def __init__(self, api_key: str, model: str, logger: logging.Logger | None = None):
        self.api_key = api_key
        self.model   = model
        self.logger  = logger
        self._client = genai.Client(api_key=api_key)

    def translate(
        self,
        content: str,
        system_prompt: str,
        temperature: float = 0.2,
        max_retries: int = DEFAULT_MAX_RETRIES,
    ) -> str:
        """
        Envoie `content` à Gemini avec `system_prompt` et retourne le texte généré.
        Relance automatiquement sur les erreurs 429 / 503 / quota / timeout.
        """
        for attempt in range(max_retries + 1):
            try:
                response = self._client.models.generate_content(
                    model=self.model,
                    contents=content,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        temperature=temperature,
                        top_p=0.95,
                        top_k=40,
                        response_mime_type="text/plain",
                    ),
                )
                if not response.text:
                    raise RuntimeError("Réponse Gemini vide")
                return response.text.strip()

            except Exception as e:
                error_str = str(e).lower()
                is_retryable = any(
                    code in error_str
                    for code in ["429", "503", "quota", "rate", "timeout", "unavailable"]
                )
                if is_retryable and attempt < max_retries:
                    wait = min(5 * (2 ** attempt), 120)
                    msg = (
                        f"Erreur Gemini ({type(e).__name__}): {e} "
                        f"— retry {attempt + 1}/{max_retries} dans {wait}s..."
                    )
                    if self.logger:
                        self.logger.warning(msg)
                    time.sleep(wait)
                else:
                    raise
