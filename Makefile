VENV = venv
PYTHON = $(VENV)/bin/python3
PIP = $(VENV)/bin/pip
PRE_COMMIT = $(VENV)/bin/pre-commit

run: activate-venv
	$(PYTHON) web_app.py

pre-commit-check: activate-venv
	$(PRE_COMMIT) run --all-files

pre-commit-install: activate-venv
	$(PRE_COMMIT) install

activate-venv:
	. $(VENV)/bin/activate

install-req:
	$(PIP) install -r requirements-dev.txt

install-venv:
	python3 -m venv $(VENV)
	$(PIP) install -r requirements-dev.txt
