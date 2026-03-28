from __future__ import annotations

import argparse
import json

from .core import analyze_query


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Find ecosystem gaps and mispriced repos for a topic.")
    parser.add_argument("query")
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument("--model", default="hermes3")
    parser.add_argument("--host", default="http://127.0.0.1:11434")
    parser.add_argument("--heuristic", action="store_true", help="Skip Ollama and use local heuristics.")
    parser.add_argument("--format", choices=("table", "json"), default="table")
    return parser


def render_report(payload: dict[str, object]) -> str:
    lines = [f"Query: {payload['query']}", f"Engine: {payload['engine']}"]
    for bucket in ("missing", "overhyped", "undervalued"):
        lines.append(f"{bucket}:")
        for item in payload[bucket]:
            lines.append(f"- {item}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    report = analyze_query(
        args.query,
        per_page=args.limit,
        model=args.model,
        host=args.host,
        use_heuristic=args.heuristic,
    )
    payload = report.to_dict()
    if args.format == "json":
        print(json.dumps(payload, indent=2))
    else:
        print(render_report(payload))
    return 0
