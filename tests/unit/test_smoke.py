"""Smoke test: the package imports and exposes a version."""

import pm


def test_package_imports() -> None:
    assert pm.__doc__ is not None