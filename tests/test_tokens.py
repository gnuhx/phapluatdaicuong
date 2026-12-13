"""Token counting offline (D-027): right encoding per model, rough estimate when it fails."""

from src.infrastructure.llm import tokens
from tests.test_charts import CHUNKS, GROUPS, seed


def test_chat_models_use_their_own_encoding():
    assert tokens.chat_encoding("gpt-5.4-mini") == "o200k_base"
    assert tokens.chat_encoding("gpt-4o-mini") == "o200k_base"
    assert tokens.chat_encoding("mo-hinh-la") == tokens.CHAT_FALLBACK
    assert tokens.EMBED_ENCODING == "cl100k_base"


def test_counters_use_the_fake_encoding_in_tests():
    assert tokens.count_tokens("ba từ thôi") == 3
    assert tokens.chat_counter("gpt-5.4-mini")("hai từ") == 2


def test_estimate_falls_back_to_rough_when_tokenizer_fails(repo, monkeypatch):
    from src.application.ingestion.impacts import rough_estimate, run_for_document

    def offline(name):
        raise ConnectionError("cannot download encoding")

    monkeypatch.setattr(tokens, "_load", offline)
    seed(repo)
    cost = run_for_document("qd5400.pdf", repo, None, estimate_only=True,
                            counter=tokens.chat_counter("gpt-5.4-mini"))
    assert cost["status"] == "estimate" and cost["rough"] and cost["input_tokens"] > 0
    assert rough_estimate(CHUNKS, {}, GROUPS)["batches"] == 2
