"""Command-line entry point for the portfolio management system."""

from __future__ import annotations

import argparse
from pathlib import Path

from pm.agents.orchestrator import RunSummary
from pm.backtest.runner import run

DEFAULT_CONFIG = Path("data/sample/scenario.sample.yaml")


def _print_summary(summary: RunSummary) -> None:
    print(f"days={summary.days} clients={summary.clients}")
    print(f"executed_orders={summary.executed_orders} rejected_orders={summary.rejected_orders}")
    print(f"total_fills={summary.total_fills}")
    print(f"soft_breaches={summary.soft_breaches} hard_breaches={summary.hard_breaches}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pm", description="Autonomous Portfolio Management System")
    sub = parser.add_subparsers(dest="cmd")

    run_p = sub.add_parser("run", help="run the end-to-end backtest")
    run_p.add_argument("--config", default=str(DEFAULT_CONFIG))

    bench_p = sub.add_parser("bench", help="run benchmarks (Phase 7)")
    bench_p.add_argument("--config", default=str(DEFAULT_CONFIG))

    args = parser.parse_args(argv)

    if args.cmd in ("run", "bench"):
        summary = run(args.config)
        _print_summary(summary)
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())