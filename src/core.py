"""Core indexing and retrieval engine for the Project Q&A tool."""

from __future__ import annotations

import fnmatch
import json
import math
import os
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass
class Chunk:
    text: str
    source: str
    line_start: int = 0
    line_end: int = 0


@dataclass
class RankedChunk:
    chunk: Chunk
    score: float


@dataclass
class Answer:
    question: str
    answer: str
    sources: list[dict] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Base contract required by the framework
# ---------------------------------------------------------------------------


class ToolContext:
    """Provided by the framework at start() time."""

    def __init__(self, tools: dict[str, Any]):
        self._tools = tools

    def get_tool(self, name: str) -> Any:
        try:
            return self._tools[name]
        except KeyError as exc:
            raise RuntimeError(f"Tool not found: {name}") from exc

    def get_contract(self, contract_name: str) -> Any:
        for tool in self._tools.values():
            provides = getattr(tool, "contracts_provides", [])
            if contract_name in provides:
                return tool
        raise RuntimeError(f"Contract not found: {contract_name}")


class BaseTool(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        """Unique tool name matching the manifest."""

    @property
    def version(self) -> str:
        return "0.0.0"

    @abstractmethod
    def configure(self, config: dict) -> None:
        """Called once at load time with tool-specific configuration."""

    @abstractmethod
    def start(self, context: ToolContext) -> None:
        """Called after all tools are configured."""

    def stop(self) -> None:
        """Optional cleanup hook called on framework shutdown."""
        pass


# ---------------------------------------------------------------------------
# Text extraction and chunking
# ---------------------------------------------------------------------------

TEXT_EXTENSIONS = {
    ".md",
    ".txt",
    ".rst",
    ".py",
    ".js",
    ".ts",
    ".jsx",
    ".tsx",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".cfg",
    ".ini",
    ".sh",
    ".rb",
    ".go",
    ".rs",
    ".java",
    ".c",
    ".cpp",
    ".h",
    ".hpp",
    ".cs",
    ".swift",
    ".kt",
    ".scala",
    ".php",
    ".html",
    ".css",
    ".sql",
    ".dockerfile",
    ".makefile",
    ".Makefile",
}

SKIP_PATTERNS = [
    "*.min.js",
    "*.min.css",
    "*.lock",
    "package-lock.json",
    "yarn.lock",
    "Pipfile.lock",
    "poetry.lock",
    "*.pyc",
    "*.so",
    "*.dll",
    "*.exe",
    "*.png",
    "*.jpg",
    "*.jpeg",
    "*.gif",
    "*.svg",
    "*.ico",
    "*.woff",
    "*.woff2",
    "*.ttf",
    "*.eot",
    "*.mp3",
    "*.mp4",
    "*.zip",
    "*.tar.gz",
    "*.tar",
    "*.rar",
    "*.7z",
    "*.pdf",
    "*.doc",
    "*.docx",
]

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".tox",
    ".venv",
    "venv",
    "env",
    ".env",
    "dist",
    "build",
    ".claude",
    ".idea",
    ".vscode",
    "target",
    ".eggs",
    "*.egg-info",
    "examples",
    "tests",
}


def _should_skip(path: Path) -> bool:
    rel = path.as_posix()
    for part in path.parts:
        if part in SKIP_DIRS or any(fnmatch.fnmatch(part, p) for p in SKIP_DIRS if "*" in p):
            return True
    for pattern in SKIP_PATTERNS:
        if fnmatch.fnmatch(path.name, pattern):
            return True
    return False


def _is_text_file(path: Path) -> bool:
    if path.suffix.lower() in TEXT_EXTENSIONS:
        return True
    if path.name.lower() in {"dockerfile", "makefile", "dockerfile"}:
        return True
    return False


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def _chunk_text(text: str, source: str, max_chars: int = 1500, overlap: int = 200) -> list[Chunk]:
    lines = text.splitlines(keepends=True)
    chunks: list[Chunk] = []
    current_lines: list[str] = []
    current_len = 0
    line_start = 1

    def flush() -> None:
        nonlocal current_lines, current_len, line_start
        if not current_lines:
            return
        body = "".join(current_lines)
        line_end = line_start + len(current_lines) - 1
        chunks.append(Chunk(text=body, source=source, line_start=line_start, line_end=line_end))
        # overlap
        overlap_lines: list[str] = []
        overlap_len = 0
        for ln in reversed(current_lines):
            if overlap_len + len(ln) > overlap:
                break
            overlap_lines.insert(0, ln)
            overlap_len += len(ln)
        current_lines = overlap_lines
        current_len = overlap_len
        line_start = line_end - len(overlap_lines) + 1
        if line_start < 1:
            line_start = 1

    for i, line in enumerate(lines, start=1):
        if current_len + len(line) > max_chars and current_lines:
            flush()
        if not current_lines:
            line_start = i
        current_lines.append(line)
        current_len += len(line)

    flush()
    return chunks


# ---------------------------------------------------------------------------
# Simple TF-IDF retriever
# ---------------------------------------------------------------------------

_STOP_WORDS = frozenset(
    {
        "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
        "to", "of", "and", "in", "on", "at", "for", "with", "as", "by",
        "it", "its", "this", "that", "these", "those", "from", "or", "not",
        "but", "if", "then", "else", "when", "where", "how", "what", "who",
        "which", "why", "do", "does", "did", "have", "has", "had", "can",
        "could", "will", "would", "shall", "should", "may", "might", "must",
    }
)

_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)*")


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN_RE.findall(text) if t.lower() not in _STOP_WORDS and len(t) > 1]


class TfidfIndex:
    def __init__(self) -> None:
        self.chunks: list[Chunk] = []
        self.doc_freq: dict[str, int] = {}
        self.term_freq: list[dict[str, float]] = []
        self.idf: dict[str, float] = {}
        self.doc_norms: list[float] = []
        self._built = False

    def add(self, chunks: list[Chunk]) -> None:
        if self._built:
            raise RuntimeError("Index already built; create a new index to add more documents.")
        for ch in chunks:
            tokens = _tokenize(ch.text)
            freq: dict[str, int] = {}
            for t in tokens:
                freq[t] = freq.get(t, 0) + 1
            if not freq:
                continue
            self.chunks.append(ch)
            tf = {t: 1 + math.log(count) for t, count in freq.items()}
            self.term_freq.append(tf)
            for t in tf:
                self.doc_freq[t] = self.doc_freq.get(t, 0) + 1

    def build(self) -> None:
        N = len(self.chunks)
        if N == 0:
            self._built = True
            return
        self.idf = {t: math.log(N / df) for t, df in self.doc_freq.items()}
        for tf in self.term_freq:
            norm = 0.0
            for t, f in tf.items():
                w = f * self.idf[t]
                norm += w * w
            self.doc_norms.append(math.sqrt(norm) if norm else 1.0)
        self._built = True

    def query(self, q: str, top_k: int = 5) -> list[RankedChunk]:
        if not self._built:
            self.build()
        tokens = _tokenize(q)
        if not tokens or not self.chunks:
            return []
        q_freq: dict[str, int] = {}
        for t in tokens:
            q_freq[t] = q_freq.get(t, 0) + 1
        q_tf = {t: 1 + math.log(c) for t, c in q_freq.items()}
        q_vec = {t: w * self.idf.get(t, 0.0) for t, w in q_tf.items()}
        q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0

        scores: list[tuple[int, float]] = []
        for idx, tf in enumerate(self.term_freq):
            dot = 0.0
            for t, w in q_vec.items():
                if t in tf:
                    dot += w * (tf[t] * self.idf[t])
            if dot == 0.0:
                continue
            score = dot / (q_norm * self.doc_norms[idx])
            scores.append((idx, score))

        scores.sort(key=lambda x: x[1], reverse=True)
        return [RankedChunk(chunk=self.chunks[i], score=s) for i, s in scores[:top_k]]


# ---------------------------------------------------------------------------
# Prompt-based answer synthesis (no LLM dependency by default)
# ---------------------------------------------------------------------------

def _synthesize(question: str, chunks: list[RankedChunk]) -> Answer:
    """Produce a concise answer from retrieved chunks.

    Without a configured LLM backend, this returns a structured summary
    citing the top-matching passages. Callers with an LLM can replace
    this function or subclass ProjectQATool.
    """
    if not chunks:
        return Answer(
            question=question,
            answer="I could not find relevant information in the indexed project files.",
            sources=[],
        )

    parts: list[str] = []
    sources: list[dict] = []
    seen_sources: set[str] = set()

    parts.append(f"**Answer to:** _{question}_\n")

    for rc in chunks:
        ch = rc.chunk
        src_key = f"{ch.source}:{ch.line_start}-{ch.line_end}"
        if src_key in seen_sources:
            continue
        seen_sources.add(src_key)
        preview = ch.text.strip().replace("\n", " ")[:280]
        if len(ch.text.strip()) > 280:
            preview += "..."
        parts.append(f"- **{ch.source}** (lines {ch.line_start}-{ch.line_end}): {preview}")
        sources.append(
            {
                "source": ch.source,
                "line_start": ch.line_start,
                "line_end": ch.line_end,
                "score": round(rc.score, 4),
                "preview": preview,
            }
        )

    return Answer(question=question, answer="\n".join(parts), sources=sources)


# ---------------------------------------------------------------------------
# Tool implementation
# ---------------------------------------------------------------------------


class ProjectQATool(BaseTool):
    """Framework-compliant tool that indexes a project and answers questions."""

    def __init__(self) -> None:
        self._config: dict = {}
        self._index: TfidfIndex | None = None
        self._project_root: Path = Path.cwd()

    @property
    def name(self) -> str:
        return "project-qa"

    @property
    def version(self) -> str:
        return "0.1.0"

    @property
    def contracts_provides(self) -> list[str]:
        return ["project_qa"]

    def configure(self, config: dict) -> None:
        self._config = config
        root = config.get("project_root", ".")
        self._project_root = Path(root).resolve()

    def start(self, context: ToolContext) -> None:
        # Auto-index on start if configured to do so
        if self._config.get("auto_index", False):
            self.index()

    # -- Public API used by CLI / skill adapter / other tools --

    def index(self, root: str | Path | None = None, extra_patterns: list[str] | None = None) -> dict:
        """Build or rebuild the knowledge base from project files."""
        project_root = Path(root).resolve() if root else self._project_root
        patterns = extra_patterns or []
        all_chunks: list[Chunk] = []

        for dirpath, _dirnames, filenames in os.walk(project_root):
            for fname in filenames:
                fpath = Path(dirpath) / fname
                if _should_skip(fpath):
                    continue
                if not _is_text_file(fpath):
                    continue
                # extra whitelist patterns override skip logic
                if patterns and not any(fnmatch.fnmatch(fpath.name, p) for p in patterns):
                    continue
                text = _read_text(fpath)
                if not text.strip():
                    continue
                rel = fpath.relative_to(project_root).as_posix()
                chunks = _chunk_text(text, rel)
                all_chunks.extend(chunks)

        idx = TfidfIndex()
        idx.add(all_chunks)
        idx.build()
        self._index = idx
        return {"chunks": len(all_chunks), "sources": len({c.source for c in all_chunks})}

    def ask(self, question: str, top_k: int = 5) -> Answer:
        """Answer a question using the current index."""
        if self._index is None:
            raise RuntimeError("Index not built. Run index() first.")
        chunks = self._index.query(question, top_k=top_k)
        return _synthesize(question, chunks)

    def export_index(self, path: str | Path) -> None:
        """Export index metadata to JSON for inspection or caching."""
        if self._index is None:
            raise RuntimeError("Index not built.")
        data = {
            "chunks": [
                {
                    "source": c.source,
                    "line_start": c.line_start,
                    "line_end": c.line_end,
                    "text": c.text,
                }
                for c in self._index.chunks
            ],
            "doc_freq": self._index.doc_freq,
        }
        Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")

    def load_index(self, path: str | Path) -> None:
        """Load a previously exported index (rebuilds TF-IDF)."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        idx = TfidfIndex()
        for item in data["chunks"]:
            idx.add([Chunk(text=item["text"], source=item["source"], line_start=item["line_start"], line_end=item["line_end"])])
        idx.build()
        self._index = idx
