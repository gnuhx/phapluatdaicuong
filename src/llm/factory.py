"""The only place that knows which model provider we use. Switch models in .env."""

from __future__ import annotations

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from src.config.settings import Settings, get_settings
from src.llm.usage import usage


class MissingConfig(RuntimeError):
    """A required .env value is not set."""


def _key(settings: Settings) -> str:
    key = settings.openai_api_key
    if not key or not key.get_secret_value():
        raise MissingConfig("Chưa có OPENAI_API_KEY trong file .env.")
    return key.get_secret_value()


def get_llm(settings: Settings | None = None) -> BaseChatModel:
    s = settings or get_settings()
    return ChatOpenAI(model=s.chat_model, api_key=_key(s), base_url=s.openai_base_url,
                      callbacks=[usage])


def get_embeddings(settings: Settings | None = None) -> Embeddings:
    s = settings or get_settings()
    return OpenAIEmbeddings(
        model=s.embed_model, dimensions=s.embed_dimensions, api_key=_key(s),
        base_url=s.openai_base_url, chunk_size=s.embed_batch_size,
        max_retries=0,  # BatchEmbedder retries, so every retry is logged
    )
