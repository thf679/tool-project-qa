---
name: project-qa
description: Answer questions about a project by querying its documentation, configs, and source files.
type: skill
args:
  question:
    type: string
    description: The question to answer about the project.
    required: true
  project_root:
    type: string
    description: Path to the project directory to index and query.
    required: false
  top_k:
    type: integer
    description: Number of relevant passages to retrieve.
    required: false
  index_path:
    type: string
    description: Path to a pre-built exported index JSON (skips live indexing).
    required: false
---

## When to use

Invoke this skill when the user asks to:
- Learn how to run tests, build, or deploy a project
- Understand project structure, dependencies, or configuration
- Find where a specific feature or behavior is implemented
- Summarize documentation, README contents, or setup instructions
- Answer questions like "How do I ...?", "Where is ... defined?", "What does ... do?"

## How to use

1. Extract the user's question and optional project root.
2. Run the skill adapter:
   ```bash
   echo '{"question": "How do I run tests?", "project_root": ".", "top_k": 5}' | python -m src.skill_adapter
   ```
3. Parse the JSON response and present the `answer` to the user.
4. Cite the `sources` array so the user knows which files the answer came from.

## Rules
- If the project is large, suggest pre-indexing with `python -m src.cli index -o index.json` and passing `index_path` to avoid repeated scans.
- Always cite sources (file paths and line numbers) in your response.
- If the answer is unclear or sources are weak, say so rather than hallucinating.
