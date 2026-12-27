#!/bin/bash
set -euxo pipefail

poetry run ruff check --select I --fix quickpython/ tests/
poetry run ruff format quickpython/ tests/
