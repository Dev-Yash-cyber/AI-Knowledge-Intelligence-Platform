"""OpenAI embedding provider with bounded retries and timeouts."""

from openai import APIConnectionError, APITimeoutError, AsyncOpenAI, RateLimitError
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.core.errors import ExternalServiceError


class OpenAIEmbedder:
    """Generates embeddings via OpenAI Embeddings API."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "text-embedding-3-small",
        dimension: int = 1536,
        max_tokens: int = 8191,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._model = model
        self._dimension = dimension
        self._max_tokens = max_tokens
        self._client = AsyncOpenAI(api_key=api_key, timeout=timeout_seconds)

    @property
    def model_name(self) -> str:
        return f"openai:{self._model}"

    @property
    def dimension(self) -> int:
        return self._dimension

    @property
    def max_tokens(self) -> int:
        return self._max_tokens

    @retry(
        retry=retry_if_exception_type((APITimeoutError, APIConnectionError, RateLimitError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5, min=0.5, max=4.0),
        reraise=True,
    )
    async def _request_embeddings(self, texts: list[str]) -> list[list[float]]:
        response = await self._client.embeddings.create(model=self._model, input=texts)
        return [list(item.embedding) for item in response.data]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            vectors: list[list[float]] = []
            batch_size = 64
            for i in range(0, len(texts), batch_size):
                vectors.extend(await self._request_embeddings(texts[i : i + batch_size]))
            return vectors
        except Exception as exc:
            raise ExternalServiceError("OpenAI embedding request failed.") from exc

    async def embed_query(self, text: str) -> list[float]:
        vectors = await self.embed_documents([text])
        return vectors[0]
