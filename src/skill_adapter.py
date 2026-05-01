"""Claude Code skill adapter for Project Q&A.

Reads a JSON request from stdin (as provided by Claude Code's Skill tool)
and emits a JSON response with the answer.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .core import ProjectQATool


def skill_main(args: dict) -> str:
    """Entry point invoked by Claude Code when using this tool as a skill.

    Expected args:
      - question (str): The user's question.
      - project_root (str, optional): Path to the project to query.
      - top_k (int, optional): Number of passages to retrieve.
    """
    question = args.get("question", "").strip()
    if not question:
        return json.dumps({"error": "Missing required argument: question"}, indent=2)

    project_root = args.get("project_root", ".")
    top_k = args.get("top_k", 5)

    tool = ProjectQATool()
    tool.configure({"project_root": project_root})

    index_path = args.get("index_path")
    if index_path and Path(index_path).exists():
        tool.load_index(index_path)
    else:
        tool.index()

    try:
        answer = tool.ask(question, top_k=top_k)
        return json.dumps(
            {
                "question": answer.question,
                "answer": answer.answer,
                "sources": answer.sources,
            },
            indent=2,
        )
    except Exception as exc:
        return json.dumps({"error": str(exc)}, indent=2)


def main() -> None:
    args = json.load(sys.stdin)
    print(skill_main(args))


if __name__ == "__main__":
    main()
