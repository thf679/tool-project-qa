"""Standalone CLI for the Project Q&A tool."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import ProjectQATool


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="project-qa",
        description="Index a project and answer questions from its docs, configs, and source files.",
    )
    parser.add_argument("--project-root", default=".", help="Path to the project root (default: .)")
    sub = parser.add_subparsers(dest="command", required=True)

    # index
    idx = sub.add_parser("index", help="Build the knowledge base from project files.")
    idx.add_argument("--output", "-o", help="Path to save exported index JSON.")
    idx.add_argument("--pattern", action="append", help="Extra filename glob patterns to include.")

    # ask
    ask = sub.add_parser("ask", help="Ask a question about the project.")
    ask.add_argument("question", nargs="+", help="The question to answer.")
    ask.add_argument("--top-k", type=int, default=5, help="Number of source passages to retrieve.")
    ask.add_argument("--json", action="store_true", help="Output raw JSON instead of markdown.")
    ask.add_argument("--index", help="Path to a previously exported index JSON.")

    # serve (simple stdin/stdout JSON API)
    srv = sub.add_parser("serve", help="Read JSON requests from stdin and emit JSON answers.")
    srv.add_argument("--index", help="Path to a previously exported index JSON.")

    return parser


def _handle_index(args: argparse.Namespace) -> int:
    tool = ProjectQATool()
    tool.configure({"project_root": args.project_root})
    stats = tool.index(extra_patterns=args.pattern or None)
    print(f"Indexed {stats['sources']} sources into {stats['chunks']} chunks.")
    if args.output:
        tool.export_index(args.output)
        print(f"Saved index to {args.output}")
    return 0


def _handle_ask(args: argparse.Namespace) -> int:
    tool = ProjectQATool()
    tool.configure({"project_root": args.project_root})
    if args.index:
        tool.load_index(args.index)
    else:
        stats = tool.index()
        print(f"Indexed {stats['sources']} sources into {stats['chunks']} chunks.\n", file=sys.stderr)
    question = " ".join(args.question)
    answer = tool.ask(question, top_k=args.top_k)
    if args.json:
        print(
            json.dumps(
                {
                    "question": answer.question,
                    "answer": answer.answer,
                    "sources": answer.sources,
                },
                indent=2,
            )
        )
    else:
        print(answer.answer)
        if answer.sources:
            print("\n**Sources:**")
            for s in answer.sources:
                print(f"- {s['source']} L{s['line_start']}-L{s['line_end']} (score {s['score']})")
    return 0


def _handle_serve(args: argparse.Namespace) -> int:
    tool = ProjectQATool()
    tool.configure({"project_root": args.project_root})
    if args.index:
        tool.load_index(args.index)
    else:
        tool.index()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            sys.stdout.write(json.dumps({"error": f"Invalid JSON: {exc}"}) + "\n")
            sys.stdout.flush()
            continue

        question = req.get("question", "")
        top_k = req.get("top_k", 5)
        try:
            answer = tool.ask(question, top_k=top_k)
            sys.stdout.write(
                json.dumps(
                    {
                        "question": answer.question,
                        "answer": answer.answer,
                        "sources": answer.sources,
                    }
                )
                + "\n"
            )
            sys.stdout.flush()
        except Exception as exc:
            sys.stdout.write(json.dumps({"error": str(exc)}) + "\n")
            sys.stdout.flush()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "index":
        return _handle_index(args)
    if args.command == "ask":
        return _handle_ask(args)
    if args.command == "serve":
        return _handle_serve(args)
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
