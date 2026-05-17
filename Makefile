# Northstar Content Workflow — dev helpers

PY := .venv/Scripts/python.exe
ifeq ($(OS),Windows_NT)
PY := .venv/Scripts/python.exe
else
PY := .venv/bin/python
endif

.PHONY: venv install install-dev test test-cov lint format run clean

venv:
	python -m venv .venv

install: venv
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r requirements.txt

install-dev: install
	$(PY) -m pip install pytest pytest-cov ruff mypy

test:
	$(PY) -m pytest

test-cov:
	$(PY) -m pytest --cov=src --cov-report=term-missing --cov-report=html

lint:
	$(PY) -m ruff check src tests

format:
	$(PY) -m ruff format src tests

run:
	$(PY) -m uvicorn src.api.main:app --reload --port 8000

clean:
	rm -rf .pytest_cache .ruff_cache .mypy_cache .coverage htmlcov coverage.xml output
	find . -type d -name __pycache__ -exec rm -rf {} +
