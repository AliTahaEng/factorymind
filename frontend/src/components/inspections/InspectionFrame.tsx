'use client';

import { useEffect, useRef } from 'react';
import { useQuery } from '@tanstack/react-query';
import { getFrame } from '@/lib/api';
import type { BoundingBox, Inspection } from '@/types/api';

// Every frame is drawn at this width, whatever its own: the page shows them all equally wide,
// so lines and labels keep one size, from a 96 px thumbnail to a 4000 px photograph
const WIDTH = 640;
// Stands in when no frame is stored
const EMPTY_FRAME = { width: WIDTH, height: WIDTH };

function draw(canvas: HTMLCanvasElement, image: ImageBitmap | null, boxes: BoundingBox[]) {
  const pen = canvas.getContext('2d');
  if (!pen) return;
  const width = WIDTH;
  const height = image ? Math.round((WIDTH * image.height) / image.width) : EMPTY_FRAME.height;
  const density = window.devicePixelRatio || 1;
  canvas.width = width * density;
  canvas.height = height * density;
  pen.scale(density, density);

  if (image) {
    pen.imageSmoothingQuality = 'high';
    pen.drawImage(image, 0, 0, width, height);
  } else {
    pen.fillStyle = '#f3f4f6';
    pen.fillRect(0, 0, width, height);
  }

  pen.lineWidth = 3;
  pen.font = '600 16px sans-serif';
  pen.textBaseline = 'middle';
  for (const box of boxes) {
    // The API gives fractions of the frame
    const x = box.x * width;
    const y = box.y * height;
    const text = `${box.label} ${(box.confidence * 100).toFixed(0)}%`;
    const labelY = y >= 26 ? y - 26 : y;
    pen.strokeStyle = '#dc2626';
    pen.strokeRect(x, y, box.w * width, box.h * height);
    pen.fillStyle = '#dc2626';
    pen.fillRect(x - 1.5, labelY, pen.measureText(text).width + 14, 26);
    pen.fillStyle = '#ffffff';
    pen.fillText(text, x + 5.5, labelY + 13);
  }
}

export function InspectionFrame({ inspection }: { inspection: Inspection }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const boxes = inspection.bounding_boxes;

  const { data: frame, isPending, isError } = useQuery({
    queryKey: ['frame', inspection.inspection_id],
    queryFn: () => getFrame(inspection.inspection_id),
    staleTime: Infinity,
  });

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || isPending) return;
    let isStale = false;
    (async () => {
      const image = frame ? await createImageBitmap(frame).catch(() => null) : null;
      if (!isStale) draw(canvas, image, boxes);
      image?.close();
    })();
    return () => {
      isStale = true;
    };
  }, [frame, isPending, boxes]);

  const summary =
    boxes.length === 0
      ? 'no bounding boxes'
      : `${boxes.length} bounding ${boxes.length === 1 ? 'box' : 'boxes'}: ${boxes.map((b) => b.label).join(', ')}`;

  return (
    <figure className="flex flex-col gap-3">
      <canvas
        ref={canvasRef}
        width={EMPTY_FRAME.width}
        height={EMPTY_FRAME.height}
        role="img"
        aria-label={`Inspected frame, ${summary}`}
        className="h-auto w-full max-w-md rounded-lg bg-gray-100"
      />
      {isError && (
        <figcaption className="text-xs text-red-600">
          The frame could not be loaded: the boxes are drawn on an empty frame.
        </figcaption>
      )}
      {frame === null && (
        <figcaption className="text-xs text-gray-500">
          The frame of this inspection is not stored: the boxes are drawn on an empty frame.
        </figcaption>
      )}
      {inspection.model_version === 'stub-adapter' && (
        <figcaption className="text-xs text-gray-500">
          Result of the stub that stands in for the models: random scores and one fixed box.
        </figcaption>
      )}
    </figure>
  );
}
