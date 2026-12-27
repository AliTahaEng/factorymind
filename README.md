# FactoryMind: a defect-detection pipeline, ready for its models

A reference implementation of visual inspection on a factory line. Camera frames stream through **Kafka** to an inference service that asks three model slots; the results go to **PostgreSQL**, the frames to an S3 store, and an operator watches them live in a **Next.js** dashboard.

> **The three models are stubs with random scores.** YOLOv8, ViT and EfficientAD are names in the code: nothing is trained, no weights are shipped, no accuracy is claimed. Everything around them is real: the stream, the storage, the API, the dashboard, the metrics. [What real models need](#putting-real-models-in).

![The dashboard: inspections of the day, defect rate, active cameras and the live feed](docs/dashboard.jpg)

*The pipeline running on one laptop with three simulated cameras. The frames are synthetic and the scores come from the stub, so the defect rate and the latency say nothing about a real model.*

## Run it

You need Docker with about 8 GB of memory, and `make`. No account, no key, no `.env`.

```bash
git clone https://github.com/AliTahaEng/factorymind
cd factorymind
make up         # build and start everything
make simulate   # a simulated camera sends two frames a second
```

Open <http://localhost:3002> and sign in as `admin` / `admin`.

| | Address |
|---|---|
| Dashboard | <http://localhost:3002> |
| API documentation | <http://localhost:8000/docs> |
| Inference service | <http://localhost:8002/docs> |
| Grafana (`admin` / `admin`) | <http://localhost:3003> |
| Prometheus | <http://localhost:9090> |
| MLflow | <http://localhost:5001> |

The passwords and the token secret in `docker-compose.yml` are for a local machine only. `make down` stops everything **and deletes its data**.

The simulator replays pictures from an MVTec AD folder (`<category>/train|test/<class>/*.png`) if the `mvtec_data` volume holds one, and sends plain coloured frames if not.

## What works, what is a stub, what is only a draft

| Part | State |
|---|---|
| Simulated camera → Kafka → inference → Kafka → API → PostgreSQL | Works. Messages are Avro, with the schemas kept in the code |
| Ensemble | Works: three calls side by side, a defect is reported when **any one** passes its threshold |
| The three models | **Stub**: `FakeTritonAdapter` never looks at the picture. It draws random scores and, for a defect, always the same box |
| Triton adapter | Written, never run against a server. It reads one number per model, no boxes |
| Frames | Works: kept in S3 (LocalStack), served by the API to signed-in users |
| Dashboard | Works: figures of the day, live feed over a WebSocket that checks the token and ends with it, search, and the bounding boxes drawn on a canvas over the frame |
| API | Works: FastAPI, async SQLAlchemy, Alembic, JWT with roles, rate limit per client address (behind a proxy, set `FORWARDED_ALLOW_IPS`), audit log |
| Model registry page | Works on its own table (promote, roll back); nothing fills it, so it starts empty |
| Metrics | Works: both services export to Prometheus; four Grafana dashboards; the alert rules have tests, but no Alertmanager sends them anywhere |
| Logs | Promtail ships the containers' logs to Loki; read them in Grafana |
| MLflow, Schema Registry, Tempo | **Run in the stack, nothing sends to them yet** |
| `data-engineering/dbt` | Works on the API's tables, in the running stack: `pip install dbt-core==1.8.9 dbt-postgres==1.8.2`, then `make dbt-run`, `make dbt-test` |
| `data-engineering/airflow` | **Drafts.** Seven DAGs, not deployed; several read columns this database does not have |
| `training/` | **Settings only** (`params.yaml`, the list of libraries); there is no training code |
| `kubernetes/` | **Drafts**: an ingress and two network policies, never applied |

![One inspection: the frame with a bounding box drawn over it](docs/inspection.jpg)

*An inspection the stub called defective: a synthetic frame, a random score and the stub's fixed box.*

## How it fits together

```
camera-simulator ──► Kafka: raw-inspections (Avro)
                            │
                            ▼
                     inference-service ──► stub (default) or Triton: three model slots
                            │      └─────► S3: the frame
                            ▼
                     Kafka: processed-results (Avro)
                            │
                            ▼
                     api-service ──► PostgreSQL
                       │      └────► WebSocket ─┐
                       └── REST, frames ────────┴──► frontend

metrics: both services ──► Prometheus ──► Grafana ◄── Loki ◄── Promtail: logs of all containers
```

Docker Compose starts 15 services and one job that creates the Kafka topics. Five of the services are this project's: `camera-simulator`, `inference-service`, `api-service`, `frontend` and the `mlflow-server` image; the rest are PostgreSQL (pgvector), Redis, Kafka, Schema Registry, LocalStack, Prometheus, Grafana, Loki, Promtail and Tempo.

```
services/camera-simulator    sends frames into Kafka
services/inference-service   the ensemble, the stub and the Triton adapter
services/api-service         REST, live feed, ingestion, migrations
frontend/                    Next.js dashboard
monitoring/                  Prometheus rules and their tests, Grafana, Loki, Promtail, Tempo
infrastructure/              Kafka topics, S3 buckets, databases
tests/                       end-to-end tests of the running stack
data-engineering/            dbt models; Airflow drafts
```

## Putting real models in

1. Train and export three models that take a `1 × 3 × 640 × 640` float image, values 0 to 1, in an input named `input__0`, and answer in `output__0`.
2. Serve them with a Triton Inference Server under the names in `services/inference-service/src/inference_service/config.py` (`yolov8_defect`, `vit_classifier`, `efficientad_anomaly`).
3. Install the client in the image (`pip install ".[ml]"`), set `ENABLE_TRITON` to `"true"` and point `TRITON_HOST` and `TRITON_PORT` at the server in `docker-compose.yml`.
4. Write the parser of the detector: `adapters/triton_adapter.py` takes the first number of the answer as the confidence and returns no boxes. This is the real work, and it depends on the exported model.
5. Choose the thresholds in `config.py` on labelled pictures. The present ones are guesses.

An unreachable model is an error in the log and in the metrics, never a part that passes as good.

## Tests

```bash
# one Python 3.11 environment for the three services, Node 22 for the front end
pip install -e "services/api-service[dev]" -e "services/inference-service[dev]" -e "services/camera-simulator[dev]"
(cd frontend && npm ci)
make test-all lint

# the whole pipeline, against the running stack
pip install -r tests/requirements.txt
make test-e2e
```

The unit and integration tests need no container. A few tests of the API need Postgres and are skipped without `TEST_DATABASE_URL`; CI sets it.

## Next

- [ ] Train the three models on MVTec AD and log the runs to MLflow
- [ ] Serve them with Triton; publish accuracy and latency here, measured, with the script that measures them
- [ ] Compare the ensemble with its best single model
- [ ] Traces from the services to Tempo, schemas to the Schema Registry

## License

MIT, see `LICENSE`.
