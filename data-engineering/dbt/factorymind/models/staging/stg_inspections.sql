-- Staging model: the inspections the api-service writes, with day and hour
SELECT
    inspection_id,
    camera_id,
    is_defective,
    anomaly_score,
    model_version,
    inspected_at,
    DATE_TRUNC('day', inspected_at)         AS inspection_date,
    DATE_TRUNC('hour', inspected_at)        AS inspection_hour
FROM {{ source('factorymind', 'inspections') }}
