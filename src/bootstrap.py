"""Composition root (≈ Program.cs): the only module in src/ that creates concrete adapters."""

from __future__ import annotations

from src.config.settings import Settings
from src.core.interfaces import Stores
from src.infrastructure.persistence.mongo.catalog import MongoDocumentCatalog
from src.infrastructure.persistence.mongo.chunk_store import MongoChunkStore
from src.infrastructure.persistence.mongo.context import MongoContext
from src.infrastructure.persistence.mongo.conversations import MongoConversationStore
from src.infrastructure.persistence.mongo.impact_store import MongoImpactStore
from src.infrastructure.persistence.mongo.ingest_writer import MongoIngestWriter
from src.infrastructure.persistence.mongo.taxonomy import MongoTaxonomyRepository


def mongo_stores(ctx: MongoContext) -> Stores:
    """Every store on one shared connection."""
    chunks, catalog = MongoChunkStore(ctx), MongoDocumentCatalog(ctx)
    return Stores(chunk_store=chunks, catalog=catalog, taxonomy_repo=MongoTaxonomyRepository(ctx),
                  impact_store=MongoImpactStore(ctx),
                  ingest_writer=MongoIngestWriter(chunks, catalog),
                  conversations=MongoConversationStore(ctx))


def connect_stores(settings: Settings, ensure_indexes: bool = False) -> Stores:
    """Raises MissingConfig without MONGODB_URI."""
    ctx = MongoContext.connect(settings)
    if ensure_indexes:
        ctx.ensure_indexes()
    return mongo_stores(ctx)
