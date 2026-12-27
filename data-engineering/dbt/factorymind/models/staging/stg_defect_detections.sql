-- Staging model: one row per bounding box; the coordinates are fractions of the frame
SELECT
    i.inspection_id || '-' || box.position  AS detection_id,
    i.inspection_id,
    box.value ->> 'label'                   AS defect_type,
    (box.value ->> 'confidence')::float     AS confidence,
    (box.value ->> 'x')::float              AS x,
    (box.value ->> 'y')::float              AS y,
    (box.value ->> 'w')::float              AS w,
    (box.value ->> 'h')::float              AS h
FROM {{ source('factorymind', 'inspections') }} i
CROSS JOIN LATERAL json_array_elements(i.bounding_boxes) WITH ORDINALITY AS box (value, position)
