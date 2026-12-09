PYTHON ?= .venv/bin/python
DBT ?= .venv/bin/dbt

.PHONY: help up down logs ps health test seed dbt export dashboard

help:
	@printf '%s\n' \
	  'make up        Build and start the full local stack' \
	  'make down      Stop the stack and keep its volumes' \
	  'make logs      Follow service logs' \
	  'make ps        Show service status' \
	  'make health    Check Airflow and dashboard endpoints' \
	  'make test      Run the Python test suite' \
	  'make seed      Generate synthetic bronze fixtures' \
	  'make dbt       Build and test the dbt project' \
	  'make export    Export gold marts to data/serve' \
	  'make dashboard Run Streamlit outside Docker'

up:
	docker compose up -d --build
	docker compose ps

down:
	docker compose down

logs:
	docker compose logs -f --tail=100

ps:
	docker compose ps

health:
	curl -fsS http://localhost:8081/api/v2/monitor/health >/dev/null
	curl -fsS http://localhost:8501/_stcore/health >/dev/null
	@printf '%s\n' 'Airflow and dashboard are healthy'

test:
	PYTHONPATH=. $(abspath $(PYTHON)) -m pytest tests/ -v

seed:
	$(abspath $(PYTHON)) scripts/seed_ci_fixtures.py

dbt: dbt/dbt_packages
	cd dbt && $(abspath $(DBT)) build --profiles-dir .

# dbt_packages is git-ignored, so a fresh clone needs dbt deps first.
dbt/dbt_packages: dbt/packages.yml dbt/package-lock.yml
	cd dbt && $(abspath $(DBT)) deps
	@touch $@

export:
	$(abspath $(PYTHON)) scripts/export_gold_marts.py

dashboard:
	cd dashboard && $(abspath $(PYTHON)) -m streamlit run app.py
