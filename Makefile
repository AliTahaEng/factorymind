.PHONY: up up-infra down build test-api test-inference test-simulator test-frontend test-e2e test-all lint format simulate dbt-run dbt-test

up:
	docker compose up --build -d

down:
	docker compose --profile simulation down -v

build:
	docker compose build

up-infra:
	docker compose up postgres redis kafka kafka-init schema-registry localstack mlflow-server -d

test-api:
	cd services/api-service && python -m pytest tests/ -v --cov=src

test-inference:
	cd services/inference-service && python -m pytest tests/ -v --cov=src

test-simulator:
	cd services/camera-simulator && python -m pytest tests/ -v

test-frontend:
	cd frontend && npm test

# Against the running stack: make up && make simulate
test-e2e:
	cd tests && python -m pytest e2e -v

test-all: test-api test-inference test-simulator test-frontend

lint:
	cd services/api-service && ruff check .
	cd services/inference-service && ruff check .
	cd services/camera-simulator && ruff check .
	cd frontend && npm run lint && npm run type-check

format:
	cd services/api-service && ruff format src/
	cd services/inference-service && ruff format src/

simulate:
	docker compose --profile simulation up camera-simulator -d

dbt-run:
	cd data-engineering/dbt/factorymind && dbt run

dbt-test:
	cd data-engineering/dbt/factorymind && dbt test
