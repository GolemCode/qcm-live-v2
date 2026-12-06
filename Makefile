# Commandes du projet : les mêmes en local et en CI. Toujours uv, jamais pip.
# Les vérifications lisent .env.test (versionné, sans secret) ; .env (local) n'est jamais lu.
CHECK := uv run --env-file .env.test
RUN := uv run --env-file .env

.DEFAULT_GOAL := help
.PHONY: help setup run superuser demo demo-complete classe lint test e2e verify mesures

help: ## Liste des commandes
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-14s %s\n", $$1, $$2}'

.env:
	uv run --no-project python scripts/gen_env.py

setup: .env ## Installe dépendances, navigateur de test et base
	uv sync --locked
	uv run playwright install --only-shell chromium
	$(RUN) python manage.py migrate

run: .env ## Serveur de développement (http://localhost:8000)
	$(RUN) python manage.py migrate
	$(RUN) python manage.py runserver

superuser: .env ## Crée un compte enseignant
	$(RUN) python manage.py createsuperuser

# Les trois cibles suivantes appellent des commandes que la boucle réalise (DEM-02, DEM-03, CLA-01).
demo: .env ## Démonstration : compte, groupe et QCM fictifs (DEM-02)
	$(RUN) python manage.py migrate
	$(RUN) python manage.py demo

demo-complete: .env ## Démonstration complète, dans une base à part (DEM-03)
	$(RUN) python manage.py demo --complete

classe: .env ## Mode classe : serveur de production local pour les téléphones (CLA-01)
	$(RUN) python manage.py classe

lint: ## ruff, format, pyright, checks Django, migrations à jour
	uv run ruff check .
	uv run ruff format --check .
	uv run pyright
	$(CHECK) python manage.py check
	$(CHECK) python manage.py makemigrations --check --dry-run

test: ## Tests unitaires (rapides)
	$(CHECK) pytest tests/unit -q

e2e: ## Tests de bout en bout seuls
	$(CHECK) pytest tests/e2e -q

verify: lint ## Tout, comme la CI : tests, couverture du code ≥ 90 %, couverture de la spec
	$(CHECK) pytest -q --spec-check --cov --cov-report=term-missing $(PYTEST_ARGS)

mesures: ## Mesures des agents de la boucle, relevées sur les tickets
	GITHUB_REPOSITORY=GolemCode/qcm-live-v2 uv run --no-project python scripts/loop/boucle.py report
