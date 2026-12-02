"""Check an answer against a reference policy."""

from .checker import check

__all__ = ["check"]


def load_tests(loader, tests, pattern):
    """Discover the test directory from the repository root."""
    from pathlib import Path
    from unittest import TestLoader

    test_dir = Path(__file__).resolve().parent.parent / "tests"
    return TestLoader().discover(str(test_dir), pattern=pattern)
