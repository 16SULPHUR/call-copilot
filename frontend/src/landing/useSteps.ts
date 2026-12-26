// The clock behind everything on the first page that plays by itself.
//
// It stands still while nobody can see it, and for people who asked their computer for less motion.
// They start at the end, where everything is there to read.

import { type RefObject, useEffect, useState } from "react";

type Options = { count: number; ms: number; first: number; last: number };

export function useSteps(place: RefObject<Element | null>, { count, ms, first, last }: Options) {
  const [calm] = useState(() => matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [playing, setPlaying] = useState(!calm);
  const [step, setStep] = useState(calm ? last : first);
  const [seen, setSeen] = useState(false);

  useEffect(() => {
    if (!place.current || !("IntersectionObserver" in window)) return;
    const watcher = new IntersectionObserver(([now]) => setSeen(now?.isIntersecting ?? false), { threshold: 0.3 });
    watcher.observe(place.current);
    return () => watcher.disconnect();
  }, [place]);

  // `step` is in the list, so a click on a step also gives that step its full time.
  useEffect(() => {
    if (!playing || !seen) return;
    const waiting = setTimeout(() => setStep((step + 1) % count), ms);
    return () => clearTimeout(waiting);
  }, [playing, seen, step, count, ms]);

  return { step, setStep, playing, setPlaying };
}
