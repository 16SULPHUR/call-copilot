// The moving wave while people talk. It shows the real loudness of the call, a few times a second.

import { useEffect, useRef } from "react";

const BAR = 4; // pixels, and as much space after it
const STEP_MS = 60;

export function SoundWave({ loudness }: { loudness: () => number }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const drawing = canvas.current?.getContext("2d");
    if (!canvas.current || !drawing) return;
    const { clientWidth, clientHeight } = canvas.current;
    // Screens with small pixels need more of them, or the bars look blurred.
    const sharp = window.devicePixelRatio || 1;
    canvas.current.width = clientWidth * sharp;
    canvas.current.height = clientHeight * sharp;
    drawing.scale(sharp, sharp);
    drawing.fillStyle = getComputedStyle(canvas.current).color;

    const bars: number[] = Array(Math.floor(clientWidth / (2 * BAR))).fill(0);
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const drawAll = () => {
      drawing.clearRect(0, 0, clientWidth, clientHeight);
      bars.forEach((loud, index) => {
        const height = Math.max(BAR, loud * clientHeight);
        drawing.beginPath();
        drawing.roundRect(index * 2 * BAR, (clientHeight - height) / 2, BAR, height, BAR / 2);
        drawing.fill();
      });
    };
    drawAll();
    if (calm) return;
    const ticking = setInterval(() => {
      bars.shift();
      bars.push(loudness());
      drawAll();
    }, STEP_MS);
    return () => clearInterval(ticking);
  }, [loudness]);
  return <canvas ref={canvas} className="wave" aria-hidden="true" />;
}
