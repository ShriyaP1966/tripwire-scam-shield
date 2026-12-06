# Common tasks. On Windows without make, run the commands after each target directly.
PY ?= python

.PHONY: install run test test-fast lint lint-js format format-js typecheck audit eval bench i18n preflight check

install:  ## install runtime and development dependencies, plus Chromium for browser tests
	$(PY) -m pip install -r requirements-dev.txt
	$(PY) -m playwright install chromium

run:  ## serve the app on http://127.0.0.1:8000 with auto-reload
	$(PY) -m uvicorn app.main:app --reload

test:  ## every test, with coverage (browser tests skip if no browser is installed)
	$(PY) -m pytest --cov

test-fast:  ## unit and API tests only
	$(PY) -m pytest -m "not e2e"

lint:  ## ruff lint and format check
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .

lint-js:  ## ESLint and Prettier on the front end (needs Node; run `npm ci` once)
	npx eslint web
	npx prettier --check web

format-js:  ## apply Prettier to the front end
	npx prettier --write web

format:  ## apply ruff formatting and safe fixes
	$(PY) -m ruff format .
	$(PY) -m ruff check --fix .

typecheck:  ## mypy --strict on app/
	$(PY) -m mypy

audit:  ## known vulnerabilities in pinned runtime dependencies
	$(PY) -m pip_audit -r requirements.txt

eval:  ## precision, recall and false alarms on the labelled corpus
	$(PY) scripts/eval.py

bench:  ## p50/p95/p99 latency for 2,000-character input
	$(PY) scripts/bench.py

i18n:  ## every language has every key and the same placeholders
	$(PY) scripts/check_i18n.py

preflight:  ## release gate: repo hygiene, authorship, ruff, mypy, tests
	$(PY) scripts/preflight.py

check: lint lint-js typecheck test i18n audit  ## everything CI runs before preflight
