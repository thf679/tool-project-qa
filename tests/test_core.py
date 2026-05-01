"""Unit tests for the core indexing and retrieval engine."""

from pathlib import Path

from src.core import (
    Chunk,
    ProjectQATool,
    TfidfIndex,
    _chunk_text,
    _is_text_file,
    _should_skip,
    _tokenize,
)


def test_tokenize_basic():
    assert _tokenize("How do I run tests?") == ["run", "tests"]


def test_should_skip_node_modules():
    assert _should_skip(Path("node_modules/foo.js")) is True
    assert _should_skip(Path("src/main.py")) is False


def test_is_text_file():
    assert _is_text_file(Path("README.md")) is True
    assert _is_text_file(Path("image.png")) is False


def test_chunk_text_splits():
    text = "line1\nline2\nline3\n"
    chunks = _chunk_text(text, "test.txt", max_chars=12, overlap=0)
    assert len(chunks) >= 1
    assert chunks[0].source == "test.txt"
    assert chunks[0].line_start == 1


def test_tfidf_index_add_and_query():
    idx = TfidfIndex()
    idx.add([Chunk(text="Run tests with pytest.", source="README.md", line_start=1, line_end=1)])
    idx.add([Chunk(text="Build with make build.", source="Makefile", line_start=1, line_end=1)])
    idx.build()
    results = idx.query("how to run tests", top_k=2)
    assert len(results) >= 1
    assert "README" in results[0].chunk.source


def test_tool_index_and_ask(tmp_path: Path):
    readme = tmp_path / "README.md"
    readme.write_text("## Setup\nRun `make install` to install dependencies.\n")
    makefile = tmp_path / "Makefile"
    makefile.write_text("install:\n\tpip install -r requirements.txt\n")

    tool = ProjectQATool()
    tool.configure({"project_root": str(tmp_path)})
    stats = tool.index()
    assert stats["sources"] == 2

    answer = tool.ask("How do I install dependencies?")
    assert "make install" in answer.answer or "README" in answer.answer
    assert len(answer.sources) >= 1
