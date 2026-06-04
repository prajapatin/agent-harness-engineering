"""Tests for the memory subsystem: long-term semantic memory (ChromaDB)."""

import tempfile
from pathlib import Path

import pytest

from harness.core.config import HarnessConfig
from harness.memory.long_term import LongTermMemory


@pytest.fixture
def temp_config(tmp_path):
    """Create a config with temporary directories."""
    return HarnessConfig(
        chroma_persist_dir=tmp_path / "chroma",
        short_term_memory_db=tmp_path / "checkpoints.db",
    )


@pytest.fixture
def long_term_memory(temp_config):
    """Create and initialize a long-term memory instance."""
    mem = LongTermMemory(temp_config, collection_name="test_memory")
    mem.initialize()
    return mem


class TestLongTermMemory:
    def test_initialize(self, long_term_memory):
        assert long_term_memory.count() == 0

    def test_store_and_count(self, long_term_memory):
        long_term_memory.store("Machine 01 temperature spike at 95°C")
        assert long_term_memory.count() == 1

        long_term_memory.store("Vibration anomaly on machine 03")
        assert long_term_memory.count() == 2

    def test_store_with_metadata(self, long_term_memory):
        doc_id = long_term_memory.store(
            "Pressure drop detected",
            metadata={"machine": "machine_02", "severity": "warning"},
        )
        assert doc_id is not None

        results = long_term_memory.query("pressure issue")
        assert len(results) >= 1
        assert results[0]["metadata"]["machine"] == "machine_02"

    def test_query_semantic_search(self, long_term_memory):
        long_term_memory.store("Temperature sensor reading very high at 98 degrees")
        long_term_memory.store("Vibration levels normal at 2.5 mm/s")
        long_term_memory.store("Pressure gauge shows 5.2 bar, within range")

        results = long_term_memory.query("heat problem", n_results=2)
        assert len(results) >= 1
        # The temperature document should be most relevant
        assert "temperature" in results[0]["document"].lower() or "98" in results[0]["document"]

    def test_delete(self, long_term_memory):
        doc_id = long_term_memory.store("Test document to delete")
        assert long_term_memory.count() == 1

        long_term_memory.delete(doc_id)
        assert long_term_memory.count() == 0

    def test_clear(self, long_term_memory):
        long_term_memory.store("doc1")
        long_term_memory.store("doc2")
        long_term_memory.store("doc3")
        assert long_term_memory.count() == 3

        long_term_memory.clear()
        assert long_term_memory.count() == 0

    def test_upsert_same_id(self, long_term_memory):
        long_term_memory.store("Original text", doc_id="fixed_id")
        assert long_term_memory.count() == 1

        long_term_memory.store("Updated text", doc_id="fixed_id")
        assert long_term_memory.count() == 1

        results = long_term_memory.query("Updated")
        assert "Updated text" in results[0]["document"]
