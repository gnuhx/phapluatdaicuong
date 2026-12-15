"""All runtime configuration. Change models by editing .env only."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    openai_api_key: SecretStr | None = None
    openai_base_url: str | None = None  # set this if the school provides its own gateway
    mongodb_uri: SecretStr | None = None
    mongodb_db: str = "phapluat"
    # Admin actions (delete all chats, delete documents). Unset: the buttons are hidden.
    admin_token: SecretStr | None = None
    # web_search tool (D-032): no key -> the tool is not offered, the agent uses the store only
    tavily_api_key: SecretStr | None = None
    web_domains: str = "vbpl.vn,gov.vn,chinhphu.vn,quochoi.vn"  # official sources, comma list
    web_max_pages: int = 3
    web_max_chars: int = 3000  # per page, after cleaning
    # VietMap (Sprint 8, D-035). The tile key IS sent to the browser (style.json needs it):
    # restrict it by HTTP referer on VietMap's "Manage API Key" page. The services key
    # (Search/Place) is used by the backend only and never reaches a page.
    # No tile key: the map tab is hidden and the app runs as before.
    vietmap_tile_key: SecretStr | None = None
    vietmap_services_key: SecretStr | None = None
    vietmap_style: str = "lm"  # lm (sáng) | tm (đường) | dm (tối) | hm (vệ tinh)

    chat_model: str = "gpt-5.4-mini"
    embed_model: str = "text-embedding-3-small"
    embed_dimensions: int = 1536  # must match embed_model; changing it means re-indexing

    top_k: int = 5
    # Best Atlas score below this: the search is retried with legal-term rewrites, and if it
    # stays below, the tool flags "kho_co_the_thieu" (measured: related 0.72+, unrelated ~0.63).
    weak_score: float = 0.70
    fusion_variants: int = 4  # Fusion RAG: rewritten queries per search (plus the original)
    # MCP: set MCP_URL (e.g. http://mcp:8000/mcp) and the agent gets its tools from the MCP
    # server instead of calling MongoDB directly. FUSION_RAG is the server's own default.
    mcp_url: str | None = None
    mcp_host: str = "0.0.0.0"
    mcp_port: int = 8000
    fusion_rag: bool = False
    chunk_size: int = 800  # fallback splitter (documents without "Điều")
    chunk_overlap: int = 150
    max_chars: int = 2000  # hard limit for every chunk
    embed_batch_size: int = 64
    suggestion_min_score: float = 0.68  # Atlas score 0..1; measured: related 0.72+, unrelated ~0.63

    data_dir: Path = ROOT / "data" / "raw"
    cache_dir: Path = ROOT / ".cache"
    tessdata_dir: Path = ROOT / "tessdata"


@lru_cache
def get_settings() -> Settings:
    return Settings()
