import { formatValue } from "../strategies/format";
import { CONTESTANT_COLORS } from "./colors";

export type Runner = { key: string; name: string; value: number; isBenchmark: boolean };
const ROW = 42;

/** Live order by return. Rows slide to their new place as the replay moves. */
export function Standings({ runners, focus, onFocus }: { runners: Runner[]; focus: string | null; onFocus: (key: string | null) => void }) {
  const order = [...runners].sort((a, b) => b.value - a.value || a.key.localeCompare(b.key)).map((item) => item.key);
  return <ol className="standings" style={{ height: runners.length * ROW }}>
    {runners.map((runner) => {
      const place = order.indexOf(runner.key);
      return <li key={runner.key} style={{ transform: `translateY(${place * ROW}px)` }}>
        <button className={focus === runner.key ? "is-focused" : ""} aria-pressed={focus === runner.key} onClick={() => onFocus(focus === runner.key ? null : runner.key)}>
          <span className="place">{place + 1}</span>
          <i className={runner.isBenchmark ? "swatch is-dashed" : "swatch"} style={{ color: CONTESTANT_COLORS[runner.key] }} />
          <span className="runner-name">{runner.name}</span>
          <b className={runner.value >= 0 ? "up" : "down"}>{runner.value > 0 ? "+" : ""}{formatValue(runner.value, "percent")}</b>
        </button>
      </li>;
    })}
  </ol>;
}
