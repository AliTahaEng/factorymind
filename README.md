# FactoryMind — Industrial Defect-Detection MLOps Platform

An end-to-end **reference implementation** of a visual-inspection pipeline for a factory line: camera frames stream through **Kafka** to a **three-model computer-vision ensemble**, results are tracked in **MLflow**, everything is observable with **Prometheus / Grafana / Loki / Tempo**, and an operator dashboard shows detections in real time.

> **Status:** personal portfolio project (March 2026). The camera feed is **simulated**, object storage is **LocalStack** (S3-compatible, no AWS account), and the inference service runs a **stub adapter** by default (`ENABLE_TRITON=false`) — **no trained models are shipped yet**. Training on MVTec AD and enabling the Triton adapter is the next milestone (see *Roadmap*). No accuracy numbers are claimed.

## Architecture

```
 camera-simulator ──► Kafka topic raw-inspections (Avro, Schema Registry)
                                  │
                                  ▼
                        inference-service  ── EnsembleService ──► TritonAdapter (YOLOv8 · ViT · EfficientAD)
                                  │                            └─► FakeTritonAdapter (default in dev)
                                  ▼
                        Kafka topic processed-results ──► api-service (FastAPI, async SQLAlchemy, Alembic, JWT)
                                                                │            │
                                          PostgreSQL (pgvector) ┘            └──► WebSocket ──► frontend (Next.js)
                                                                                    HTML Canvas bounding-box overlays,
                                                                                    TanStack Query, Zustand, Recharts
 mlflow-server (experiments, model registry; artifacts in LocalStack S3)
 prometheus · grafana · loki · promtail · tempo (metrics, logs, traces for every service)
```

Docker Compose defines **14 services**: `postgres` (pgvector), `redis`, `kafka`, `schema-registry`, `localstack`, `mlflow-server`, `inference-service`, `api-service`, `camera-simulator`, `frontend`, `prometheus`, `grafana`, `loki`, `tempo`. Five of them (`api-service`, `inference-service`, `camera-simulator`, `mlflow-server` image config, `frontend`) are this project's own code; the rest are off-the-shelf infrastructure.

Also in the repo (scaffolded, not deployed): `data-engineering/` (Airflow DAGs, dbt models), `training/` (training entry points), `kubernetes/` (Helm chart, ingress and network-policy manifests), `infrastructure/terraform/`, and `tests/` (unit, integration, e2e, load, drift and model-promotion suites).

## Key features

- Event-driven pipeline with Avro-typed Kafka topics and a Confluent Schema Registry
- Ensemble inference service with pluggable adapters (Triton Inference Server or a local stub) and configurable threshold-based voting across detection, classification and anomaly models
- MLflow experiment tracking and model registry backed by S3-compatible storage
- Full observability stack (metrics, logs, distributed traces) across all services
- Operator dashboard with a live WebSocket feed and pixel-accurate bounding-box overlays on the preprocessed model input
- Async FastAPI API with SQLAlchemy, Alembic migrations and JWT auth

## Tech stack

Python, FastAPI, SQLAlchemy (async), Alembic, Pydantic, Apache Kafka, fastavro, Confluent Schema Registry, MLflow, Triton Inference Server (adapter), YOLOv8, ViT, EfficientAD, PostgreSQL (pgvector), Redis, LocalStack (S3), boto3, Prometheus, Grafana, Loki, Tempo, Next.js, TypeScript, TanStack Query, Zustand, Recharts, Tailwind CSS, Docker Compose, Airflow, dbt, Helm, Terraform.

## Running locally

Requirements: Docker Desktop (≥ 8 GB RAM recommended), `make`.

```bash
git clone https://github.com/AliTahaEng/factorymind
cd factorymind

make up-infra      # postgres, redis, kafka, schema-registry, localstack, mlflow, monitoring
make up            # api-service, inference-service, camera-simulator, frontend
make simulate      # start streaming simulated inspections

# UIs
#   dashboard  http://localhost:3000     API docs  http://localhost:8000/docs
#   MLflow     http://localhost:5000     Grafana   http://localhost:3001
```

Tests: `make test-all` (or `make test-api`, `make test-inference`). Data models: `make dbt-run && make dbt-test`.

To use real models: place exported models in the `triton_models` volume, set `ENABLE_TRITON=true` and point `TRITON_HOST` / `TRITON_PORT` at a Triton server (see `docker-compose.yml`).

## Project structure

```
services/api-service         FastAPI, WebSocket feed, persistence
services/inference-service   EnsembleService, adapters/triton_adapter.py, adapters/fake_triton_adapter.py
services/camera-simulator    replays frames into Kafka
services/mlflow-server       MLflow image configuration
frontend/                    Next.js operator dashboard
infrastructure/              kafka, localstack, postgres init, terraform
monitoring/                  prometheus, grafana dashboards, loki, promtail, tempo
data-engineering/            airflow DAGs, dbt models
training/                    training scripts (YOLOv8 / ViT / EfficientAD)
kubernetes/                  helm chart, manifests
tests/                       unit, integration, e2e, load, drift, model_promotion
```

## Evaluation and known limitations

- **No trained models and no accuracy numbers.** The default adapter returns synthetic scores so the pipeline can be exercised end-to-end.
- Camera input is a simulator replaying images; there is no real camera integration.
- S3 is emulated with LocalStack; the Terraform and Kubernetes assets have not been applied to a real environment.
- "Ensemble voting" has not been evaluated against single-model baselines yet.

## Roadmap

- [ ] Train YOLOv8, ViT and EfficientAD on **MVTec AD** with the scripts in `training/`; log runs to MLflow
- [ ] Export models to Triton, enable the real adapter, and publish mAP50 / accuracy / AUROC and p95 latency here
- [ ] Ablation: ensemble vs best single model (false-alarm rate at equal recall)
- [ ] Deploy the Helm chart to a local kind/minikube cluster
- [ ] Screenshots / demo video of the dashboard

## Screenshots

_Coming soon._

## License

MIT — see `LICENSE`.
