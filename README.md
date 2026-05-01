# tool-project-qa

A modular **Project Q&A Assistant** that answers natural-language questions about a codebase by indexing its documentation, configuration files, and source code. It is designed to plug into the [Modular Tools Framework](ARCHITECTURE.md) as a standalone tool but also works on its own.

## Features

- **Lightweight indexing** — Scans text-based project files (README, docs, configs, code) and chunks them into a searchable knowledge base.
- **TF-IDF retrieval** — Ranks passages by relevance without requiring heavy ML dependencies.
- **Sourced answers** — Every answer cites the file path and line numbers it came from.
- **CLI + API** — Use interactively from the terminal, pipe JSON via `serve`, or integrate as a framework tool / Claude Code skill.
- **Pluggable backend** — Swap the built-in TF-IDF retriever or `_synthesize()` function for an LLM-based backend when needed.

## Quick Start

### Prerequisites

- Python 3.10+

### Installation

```bash
# Clone the repo
git clone https://github.com/your-org/tool-project-qa.git
cd tool-project-qa

# Create a virtual environment (recommended)
python -m venv .venv
source .venv/bin/activate

# Install in editable mode
pip install -e .
```

### Usage

#### 1. Index and ask (one-shot)

```bash
project-qa ask "How do I run tests?"
```

This automatically indexes the current directory and answers the question.

**Example questions (including harness concepts):**

```bash
project-qa ask "What is the agent loop and how does it work?"
project-qa ask "How do I configure a user-prompt-submit hook?"
project-qa ask "What memory types are available and when should I save each?"
project-qa ask "How do skills get discovered and loaded by Claude Code?"
project-qa ask "What is the permission system and how do I add allowlist entries?"
```

#### 2. Pre-build an index

```bash
project-qa index -o index.json
project-qa ask --index index.json "How do I install dependencies?"
```

#### 3. JSON API mode

```bash
# Pre-index first
project-qa index -o index.json

# Then serve JSON requests
project-qa serve --index index.json
```

Input (line-delimited JSON):

```json
{"question": "What is the build command?", "top_k": 3}
```

Output:

```json
{
  "question": "What is the build command?",
  "answer": "...",
  "sources": [
    {"source": "Makefile", "line_start": 1, "line_end": 2, "score": 0.85, "preview": "build:\n\tgo build ./..."}
  ]
}
```

## Framework Integration

### As a Composite Project Tool

Add the tool to your composite project's `tools.lock`:

```yaml
schema_version: 1
registry:
  - name: project-qa
    source: github.com/your-org/tool-project-qa
    version: v0.1.0
    path: tools/project-qa
```

Then bootstrap:

```bash
python scripts/bootstrap.py
```

The framework loads `tool.yaml`, instantiates `ProjectQATool`, and exposes the `project_qa` contract to other tools.

### As a Claude Code Skill

This repo includes `SKILL.md`, which registers the tool as a Claude Code skill. In a composite project, run:

```bash
python -m platform_core install-skills
```

Claude Code can then route prompts such as "How do I run tests?" directly to this tool.

You can also invoke the skill adapter manually:

```bash
echo '{"question": "How do I run tests?", "project_root": "."}' | python -m src.skill_adapter
```

## Project Structure

```
tool-project-qa/
├── README.md                  # This file
├── CHANGELOG.md               # Version history
├── LICENSE
├── OWNER                      # Maintainer contact
├── tool.yaml                  # Framework manifest
├── SKILL.md                   # Claude Code skill definition
├── pyproject.toml             # Python packaging
├── schemas/
│   └── qa-input.json          # Input JSON schema
├── src/
│   ├── __init__.py            # Exports ProjectQATool
│   ├── core.py                # Indexing + retrieval engine
│   ├── cli.py                 # Standalone CLI
│   └── skill_adapter.py       # Claude Code skill adapter
├── tests/
│   └── test_core.py           # Unit tests
└── examples/
    └── basic-config.yaml      # Example framework config
```

## Configuration

When the framework calls `configure()`, it passes a dictionary with these keys:

| Key           | Type   | Default | Description                                  |
|---------------|--------|---------|----------------------------------------------|
| `project_root`| str    | `"."`   | Path to the project to index.                |
| `auto_index`  | bool   | `false` | Whether to index automatically at `start()`. |

## Testing

```bash
pytest tests/
```

## Extending

### Adding a new retriever backend

Subclass or replace `TfidfIndex` in `src/core.py`:

```python
class MyRetriever:
    def add(self, chunks: list[Chunk]) -> None: ...
    def build(self) -> None: ...
    def query(self, q: str, top_k: int) -> list[RankedChunk]: ...
```

Then inject it into `ProjectQATool`.

### Adding an LLM synthesizer

Replace `_synthesize()` in `src/core.py` with a function that calls your LLM API, passing the retrieved chunks as context.

## License

MIT
