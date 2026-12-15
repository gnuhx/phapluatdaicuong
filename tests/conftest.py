from pathlib import Path

import pytest

from src.bootstrap import make_ocr
from src.domain.models import SearchHit
from src.infrastructure.settings import ROOT, Settings

RAW = ROOT / "data" / "raw"


def raw_file(name: str) -> Path:
    """Real documents are not in git (data/ is ignored): skip when absent."""
    path = RAW / name
    if not path.exists():
        pytest.skip(f"thiếu {path}")
    return path


class FakeEncoding:
    """Stands in for a tiktoken encoding: one token per word, nothing to download."""

    def __init__(self, name):
        self.name = name

    def encode(self, text):
        return text.split()


@pytest.fixture(autouse=True)
def offline_tokens(monkeypatch):
    """tiktoken downloads its encodings on first use: never let a test touch the network."""
    from src.infrastructure.llm import tokens

    monkeypatch.setattr(tokens, "_load", FakeEncoding)


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings(_env_file=None)  # never read the real .env in tests


@pytest.fixture(scope="session")
def ocr_ready(settings):
    if not make_ocr(settings).available:
        pytest.skip("chưa cài OCR: bash scripts/setup_ocr.sh")


class FakeStores:
    """In-memory database shared by small fakes, one per store port (like Stores in prod).

    Tests read and seed the raw data (`chunks`, `doc_rows`, `taxonomy`, `pending`...) here and
    pass the store they need: `repo.chunk_store`, `repo.catalog`, `repo.taxonomy_repo`,
    `repo.impact_store`, `repo.ingest_writer`. Code taking a whole `Stores` gets `repo` itself.
    """

    def __init__(self):
        self.manifests, self.docs, self.chunks = {}, {}, {}
        self.taxonomy, self.pending, self.reviews = {}, [], []
        self.suggestions, self.score = {}, 0.9
        self.doc_rows = {}  # documents collection, for list_documents()
        self.impact_rows, self.impact_runs = [], {}
        self.plan_rows, self.plan_runs, self.geo_cache = [], {}, {}
        self.chunk_store = FakeChunkStore(self)
        self.catalog = FakeCatalog(self)
        self.taxonomy_repo = FakeTaxonomy(self)
        self.impact_store = FakeImpactStore(self)
        self.ingest_writer = FakeIngestWriter(self)
        self.conversations = None
        self.plan_store = FakePlanStore(self)
        self.geocode_cache = FakeGeocodeCache(self)


class FakeChunkStore:
    def __init__(self, db: FakeStores):
        self.db = db

    def search(self, vector, k, filters=None):
        rows = [c for c in self.db.chunks.values()
                if all(c.metadata.get(f) == v for f, v in (filters or {}).items())]
        return [SearchHit(c, self.db.score) for c in rows[:k]]

    def get_by_ids(self, ids):
        return [self.db.chunks[i] for i in ids if i in self.db.chunks]

    def get_section(self, van_ban, labels):
        rows = [c for c in self.db.chunks.values()
                if van_ban in (c.metadata.get("so_hieu"), c.metadata.get("source"))
                and all(label in c.metadata.get("path", []) for label in labels)]
        return sorted(rows, key=lambda c: c.id)

    def list_chunks(self, source):
        return sorted((c for c in self.db.chunks.values() if c.metadata.get("source") == source),
                      key=lambda c: c.id)


class FakeCatalog:
    def __init__(self, db: FakeStores):
        self.db = db

    def manifest(self, source):
        return self.db.manifests.get(source)

    def so_hieu_owner(self, so_hieu):
        return next((s for s, d in self.db.docs.items() if d.meta.so_hieu == so_hieu), None)

    def list_documents(self):
        return [{"source": s, **d} for s, d in self.db.doc_rows.items()]

    def get_document(self, source):
        row = self.db.doc_rows.get(source)
        return {"source": source, **row} if row else None

    def save_suggestions(self, source, suggestions):
        self.db.suggestions[source] = suggestions

    def all_suggestions(self):
        return [{**s, "source": src} for src, d in self.db.doc_rows.items()
                for s in d.get("suggestions", [])]


class FakeTaxonomy:
    def __init__(self, db: FakeStores):
        self.db = db

    def groups(self, loai):
        return self.db.taxonomy.get(loai)

    def save_groups(self, loai, groups):
        self.db.taxonomy[loai] = groups

    def add_pending_groups(self, loai, groups, source):
        self.db.pending += [(loai, g, source) for g in groups]

    def pending_groups(self):
        return [{"loai_van_ban": lo, "group": g, "sources": [s]} for lo, g, s in self.db.pending]

    def resolve_pending_group(self, loai, group, approve):
        if approve:
            self.db.taxonomy.setdefault(loai, []).append(group)
        self.db.pending = [p for p in self.db.pending if p[:2] != (loai, group)]
        self.log_review({"step": "pending_group", "group": group, "approved": approve})

    def log_review(self, entry):
        self.db.reviews.append(entry)


class FakeImpactStore:
    def __init__(self, db: FakeStores):
        self.db = db

    def save_impacts(self, source, run, records):
        self.db.impact_rows = [r for r in self.db.impact_rows if r["source"] != source]
        self.db.impact_rows += [{**r, "source": source} for r in records]
        self.db.impact_runs[source] = {"source": source, **run}

    def impact_run(self, source):
        return self.db.impact_runs.get(source)

    def impacts(self, source):
        return [r for r in self.db.impact_rows if r["source"] == source]

    def impacts_for_chunks(self, ids):
        return [r for r in self.db.impact_rows if r["chunk_id"] in set(ids)]


class FakePlanStore:
    KEEP = ("geometry", "nguon", "dia_chi", "tra_theo", "ghep")

    def __init__(self, db: FakeStores):
        self.db = db

    def save_plan(self, source, run, features):
        old = {r["key"]: r for r in self.db.plan_rows if r["source"] == source}
        rows = [{**f, **{k: old[f["key"]][k] for k in self.KEEP if k in old.get(f["key"], {})},
                 "source": source} for f in features]
        self.db.plan_rows = [r for r in self.db.plan_rows if r["source"] != source] + rows
        keep = {k: v for k, v in (self.db.plan_runs.get(source) or {}).items() if k == "center"}
        self.db.plan_runs[source] = {"source": source, **run, **keep}

    def plan_run(self, source):
        return self.db.plan_runs.get(source)

    def plan_features(self, source):
        return [dict(r) for r in self.db.plan_rows if r["source"] == source]

    def set_geometry(self, source, key, geometry, nguon, extra=None):
        for r in self.db.plan_rows:
            if r["source"] == source and r["key"] == key:
                r.update({"geometry": geometry, "nguon": nguon, **(extra or {})})

    def update_run(self, source, fields):
        self.db.plan_runs[source].update(fields)

    def delete_plan(self, source):
        self.db.plan_rows = [r for r in self.db.plan_rows if r["source"] != source]
        self.db.plan_runs.pop(source, None)


class FakeGeocodeCache:
    def __init__(self, db: FakeStores):
        self.db = db

    def get(self, key):
        return self.db.geo_cache.get(key)

    def put(self, key, value):
        self.db.geo_cache[key] = value


class FakeIngestWriter:
    def __init__(self, db: FakeStores):
        self.db = db

    def replace_document(self, doc, vectors, manifest):
        assert len(vectors) == len(doc.chunks)
        self.db.chunks = {i: c for i, c in self.db.chunks.items()
                          if c.metadata["source"] != doc.source}
        self.db.chunks |= {c.id: c for c in doc.chunks}
        self.db.docs[doc.source] = doc
        self.db.manifests[doc.source] = manifest

    def delete_document(self, source):
        db = self.db
        db.chunks = {i: c for i, c in db.chunks.items() if c.metadata.get("source") != source}
        db.impact_rows = [r for r in db.impact_rows if r["source"] != source]
        db.impact_runs.pop(source, None)
        db.plan_store.delete_plan(source)
        db.pending = [p for p in db.pending if p[2] != source]
        for rows in (db.docs, db.doc_rows, db.suggestions, db.manifests):
            rows.pop(source, None)


class FakeEmbedder:
    def __init__(self):
        self.tokens_used, self.calls = 0, 0

    def embed(self, texts):
        self.calls += 1
        self.tokens_used += sum(len(t) for t in texts)
        return [[0.0, 1.0] for _ in texts]


@pytest.fixture
def repo():
    return FakeStores()


@pytest.fixture
def embedder():
    return FakeEmbedder()


class FakeConversationStore:
    """In-memory ConversationStore."""

    def __init__(self):
        self.rows = {}
        self.clock = 0

    def _tick(self):
        self.clock += 1
        return f"2026-12-12T00:00:{self.clock:02d}+00:00"

    def create(self, thread_id, title):
        from src.infrastructure.persistence.mongo.conversations import make_title

        now = self._tick()
        self.rows.setdefault(thread_id, {"_id": thread_id, "title": make_title(title),
                                         "created_at": now, "updated_at": now, "messages": []})

    def append(self, thread_id, message):
        self.rows[thread_id]["messages"].append(message)
        self.rows[thread_id]["updated_at"] = self._tick()

    def get(self, thread_id):
        return self.rows.get(thread_id)

    def recent(self, limit=30):
        rows = sorted(self.rows.values(), key=lambda r: r["updated_at"], reverse=True)[:limit]
        return [{"_id": r["_id"], "title": r["title"], "updated_at": r["updated_at"],
                 "questions": sum(m["role"] == "user" for m in r["messages"])} for r in rows]

    def delete(self, thread_id):
        self.rows.pop(thread_id, None)

    def delete_all(self):
        n = len(self.rows)
        self.rows.clear()
        return n
