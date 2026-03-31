# ═══════════════════════════════════════════════════════════════════════════════
# Makefile — Trippie AI CrewAI Project
# ═══════════════════════════════════════════════════════════════════════════════

.PHONY: help install install-dev lint typecheck test test-unit test-integration \
        test-e2e test-all run run-cli clean plot-flow

PYTHON  := python
PIP     := pip
PYTEST  := pytest
SRC     := src/trippie
TESTS   := tests

# ── Help ──────────────────────────────────────────────────────────────────────
help:
	@echo ""
	@echo "  Trippie AI — CrewAI Build Commands"
	@echo "  ────────────────────────────────────"
	@echo "  make install          Install production dependencies"
	@echo "  make install-dev      Install all deps including dev/test tools"
	@echo ""
	@echo "  make lint             Run ruff linter (auto-fix)"
	@echo "  make typecheck        Run mypy type checker"
	@echo "  make check            lint + typecheck (run before every commit)"
	@echo ""
	@echo "  make test-unit        Fast unit tests — no LLM (< 10s)"
	@echo "  make test-integration Crew tests with real LLM (< 5min)"
	@echo "  make test-e2e         5 full flow journeys (< 15min)"
	@echo "  make test-all         All test levels"
	@echo ""
	@echo "  make run              Start interactive CLI"
	@echo "  make plot-flow        Generate HTML flow visualisation"
	@echo "  make clean            Remove all __pycache__ and .pyc files"
	@echo ""

# ── Installation ──────────────────────────────────────────────────────────────
install:
	$(PIP) install -e .

install-dev:
	$(PIP) install -e ".[dev,api]"
	@echo "✓ Dev dependencies installed"

# ── Code quality ──────────────────────────────────────────────────────────────
lint:
	ruff check $(SRC) $(TESTS) --fix
	ruff format $(SRC) $(TESTS)
	@echo "✓ Linting complete"

typecheck:
	mypy $(SRC) --ignore-missing-imports
	@echo "✓ Type checking complete"

check: lint typecheck
	@echo "✓ All checks passed"

# ── Tests ─────────────────────────────────────────────────────────────────────
test-unit:
	@echo "Running unit tests (no LLM)..."
	$(PYTEST) $(TESTS)/unit/ -v -m unit --timeout=30
	@echo "✓ Unit tests passed"

test-integration:
	@echo "Running integration tests (real LLM)..."
	$(PYTEST) $(TESTS)/integration/ -v -m integration --timeout=120
	@echo "✓ Integration tests passed"

test-e2e:
	@echo "Running 5 mandatory E2E journeys..."
	$(PYTEST) $(TESTS)/e2e/ -v -m e2e --timeout=300
	@echo "✓ All E2E journeys passed"

test-all: test-unit test-integration test-e2e
	@echo ""
	@echo "✓ ALL TESTS PASSED — safe to deploy"

# Quick smoke test (unit only, fast feedback)
test:
	$(PYTEST) $(TESTS)/unit/ -v --timeout=30 -q

# ── Run ───────────────────────────────────────────────────────────────────────
run-cli:
	PYTHONPATH=src $(PYTHON) -m trippie.main

# Generate HTML flow diagram (requires crewai)
plot-flow:
	PYTHONPATH=src $(PYTHON) -c "from trippie.flow import TrippieFlow; TrippieFlow().plot()"
	@echo "✓ Flow diagram saved to trippie_flow.html"

# ── Cleanup ───────────────────────────────────────────────────────────────────
clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	find . -type f -name "*.pyo" -delete 2>/dev/null || true
	find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache"   -exec rm -rf {} + 2>/dev/null || true
	@echo "✓ Cleaned"

# ── Pre-commit gate ───────────────────────────────────────────────────────────
# Run this before every PR merge:
#   make pre-commit
pre-commit: check test-unit
	@echo ""
	@echo "✓ Pre-commit checks passed — safe to push"
