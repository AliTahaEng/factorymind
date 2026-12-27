#!/bin/bash
# Create the two topics of the pipeline. Run once by the kafka-init service of docker-compose.yml.
set -e
for topic in raw-inspections processed-results; do
  kafka-topics --bootstrap-server "${BOOTSTRAP_SERVER:-kafka:9092}" --create --if-not-exists \
    --topic "$topic" --partitions 6 --replication-factor 1 --config retention.ms=86400000
done
