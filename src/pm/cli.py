"""Command-line entry point for the portfolio management system."""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from pm.agents.orchestrator import RunSummary
from pm.backtest.runner import measure_check_latency, run, run_system
from pm.backtest.report import generate_report

DEFAULT_CONFIG = Path("data/sample/scenario.sample.yaml")


def _print_summary(summary: RunSummary) -> None:
    print(f"days={summary.days} clients={summary.clients}")
    print(f"executed_orders={summary.executed_orders} rejected_orders={summary.rejected_orders}")
    print(f"total_fills={summary.total_fills}")
    print(f"soft_breaches={summary.soft_breaches} hard_breaches={summary.hard_breaches}")


def _cmd_run(config: str) -> int:
    summary = run(config)
    _print_summary(summary)
    return 0


def _cmd_bench(config: str) -> int:
    t0 = time.perf_counter()
    result = run_system(config)
    full = time.perf_counter() - t0
    _print_summary(result.summary)
    print(f"full_run_seconds={full:.2f}")

    latency = measure_check_latency()
    print(f"check_latency_p50_ms={latency['p50_ms']:.4f} p99_ms={latency['p99_ms']:.4f} n={int(latency['n'])}")

    paths = generate_report(result)
    for p in paths:
        print(f"chart={p}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pm", description="Autonomous Portfolio Management System")
    sub = parser.add_subparsers(dest="cmd")

    run_p = sub.add_parser("run", help="run the end-to-end backtest")
    run_p.add_argument("--config", default=str(DEFAULT_CONFIG))

    bench_p = sub.add_parser("bench", help="run benchmarks + generate charts")
    bench_p.add_argument("--config", default=str(DEFAULT_CONFIG))

    args = parser.parse_args(argv)

    if args.cmd == "run":
        return _cmd_run(args.config)
    if args.cmd == "bench":
        return _cmd_bench(args.config)

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())