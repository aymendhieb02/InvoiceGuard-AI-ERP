import argparse
import asyncio
import json
from decimal import Decimal
from pathlib import Path

from app.benchmarks.runner import BenchmarkRunner
from app.core.config import get_settings
from app.services.factory import build_vision_client


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run repeatable InvoiceGuard extraction benchmarks."
    )
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--numeric-tolerance", type=Decimal, default=Decimal("0.02"))
    parser.add_argument(
        "--provider", choices=("mock", "openai_compatible"), default=None
    )
    return parser


async def _run(args: argparse.Namespace) -> dict:
    runner = BenchmarkRunner(
        build_vision_client(get_settings(), provider=args.provider),
        numeric_tolerance=args.numeric_tolerance,
    )
    return await runner.run(args.dataset, args.output)


def main() -> None:
    args = build_parser().parse_args()
    if args.numeric_tolerance < 0:
        raise SystemExit("--numeric-tolerance cannot be negative")
    report = asyncio.run(_run(args))
    print(json.dumps(report["summary"], indent=2))
    if report["summary"]["failed_count"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
