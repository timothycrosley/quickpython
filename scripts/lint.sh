#!/bin/bash
set -euxo pipefail

poetry run cruft check
poetry run mypy --ignore-missing-imports quickpython/
poetry run ruff check --select I --diff quickpython/ tests/
poetry run ruff format --check quickpython/ tests/
poetry run flake8 quickpython/ tests/
poetry run safety check -i 39462
