.PHONY: run test bench lint typecheck clean

run:
	uv run python -m pm.cli run --config data/sample/scenario.sample.yaml

test:
	uv run pytest

bench:
	uv run python -m pm.cli bench --config data/sample/scenario.sample.yaml

lint:
	uv run ruff check src tests

typecheck:
	uv run mypy src

clean:
	rm -rf .venv .pytest_cache .hypothesis .mypy_cache .ruff_cache htmlcov dist build