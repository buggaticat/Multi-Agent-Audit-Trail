from __future__ import annotations

from importlib import import_module
from pathlib import Path

from setuptools import find_packages


def test_distribution_packages_are_discoverable() -> None:
    packages = set(find_packages(include=["audit_trail*", "backend*", "database*"]))

    assert {"audit_trail", "audit_trail.cli", "audit_trail.sdk", "backend", "backend.api", "database"}.issubset(
        packages
    )


def test_root_package_and_entrypoint_import() -> None:
    package = import_module("audit_trail")
    entrypoint = import_module("audit_trail.__main__")

    assert package.__file__ is not None
    assert Path(package.__file__).name == "__init__.py"
    assert callable(entrypoint.main)
