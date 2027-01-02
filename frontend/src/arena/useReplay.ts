import { useEffect, useRef, useState } from "react";

const FULL_LENGTH_MS = 15_000;
const TICK_MS = 50;

/** Moves an index from the first to the last day. At rest it sits on the last day. */
export function useReplay(length: number) {
  const last = length - 1;
  const [index, setIndex] = useState(last);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const position = useRef(last);

  useEffect(() => {
    if (!playing) return;
    const step = (last / (FULL_LENGTH_MS / TICK_MS)) * speed;
    const timer = window.setInterval(() => {
      position.current = Math.min(last, position.current + step);
      setIndex(Math.floor(position.current));
      if (position.current >= last) setPlaying(false);
    }, TICK_MS);
    return () => window.clearInterval(timer);
  }, [playing, speed, last]);

  function seek(next: number) {
    position.current = next;
    setIndex(next);
  }
  function toggle() {
    if (!playing && position.current >= last) seek(0);
    setPlaying(!playing);
  }
  return { index, last, playing, speed, setSpeed, toggle, seek: (next: number) => { setPlaying(false); seek(next); } };
}
