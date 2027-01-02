import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent } from "react";
import { formatDate, formatValue } from "./format";
import type { Kind, MetricValue } from "./types";

// Checked for colour-blind separation and contrast on the panel background.
const COLORS = ["#338ced", "#e76624", "#00a888", "#d28e05"];
const EDGE = { top: 10, right: 12, bottom: 22 };

export type ChartSeries = {
  key: string; label: string; kind: Kind; type?: "line" | "bar";
  color?: string; dashed?: boolean; faded?: boolean;
};
export type ChartMarker = { index: number; key: string; side: "BUY" | "SELL" };

function niceTicks(low: number, high: number, count: number): number[] {
  const raw = (high - low) / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * power).find((s) => s >= raw) ?? raw;
  const ticks = [];
  for (let value = Math.ceil(low / step) * step; value <= high + step * 1e-6; value += step) ticks.push(Math.abs(value) < step * 1e-6 ? 0 : value);
  return ticks;
}

function compact(value: number): string {
  const size = Math.abs(value);
  return value.toLocaleString("en-IN", { maximumFractionDigits: size >= 100 ? 0 : size >= 1 ? 1 : 3 });
}

type Props = {
  title: string; data: Array<Record<string, MetricValue> & { date: string }>; series: ChartSeries[];
  guides?: Array<{ label: string; value: number }>; zero?: boolean; height?: number;
  /** Draw only up to this index while keeping the full axes, for replays. */
  until?: number; markers?: ChartMarker[]; readout?: boolean;
  active: number | null; onActive: (index: number | null) => void;
};

export function Chart({ title, data, series, guides = [], zero = false, height = 180, until, markers = [], readout = true, active, onActive }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(700);
  useEffect(() => {
    if (!box.current) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(260, entry.contentRect.width)));
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);

  const number = (index: number, key: string) => {
    const value = data[index]?.[key];
    return typeof value === "number" ? value : null;
  };
  const values = data.flatMap((_, i) => series.map((s) => number(i, s.key))).filter((v): v is number => v !== null);
  if (values.length === 0) return <div className="chart-block"><h3>{title}</h3><p className="small-muted">Not enough history to draw this chart.</p></div>;

  const hasBars = series.some((s) => s.type === "bar");
  let low = Math.min(...values, ...guides.map((g) => g.value), ...(zero || hasBars ? [0] : []));
  let high = Math.max(...values, ...guides.map((g) => g.value), ...(zero || hasBars ? [0] : []));
  const padding = (high - low || Math.abs(high) || 1) * 0.06;
  low = hasBars && low === 0 ? 0 : low - padding;
  high += padding;

  const ticks = niceTicks(low, high, height > 220 ? 5 : 3);
  // Wide enough for the longest label, so lakh values are not cut off.
  const MARGIN = { ...EDGE, left: 14 + 6.3 * Math.max(5, ...ticks.map((tick) => compact(tick).length)) };
  const inner = { width: width - MARGIN.left - MARGIN.right, height: height - MARGIN.top - MARGIN.bottom };
  const x = (i: number) => MARGIN.left + (data.length === 1 ? inner.width / 2 : (i / (data.length - 1)) * inner.width);
  const y = (v: number) => MARGIN.top + (1 - (v - low) / (high - low)) * inner.height;
  const last = Math.min(until ?? data.length - 1, data.length - 1);
  const colorOf = (n: number) => series[n].color ?? COLORS[n % COLORS.length];
  const path = (key: string) => {
    let pen = "M";
    let out = "";
    data.forEach((_, i) => {
      if (i > last) return;
      const value = number(i, key);
      if (value === null) { pen = "M"; return; }
      out += pen + x(i).toFixed(1) + "," + y(value).toFixed(1);
      pen = "L";
    });
    return out;
  };
  const dateTicks = Array.from({ length: width < 480 ? 3 : 5 }, (_, n, count = width < 480 ? 2 : 4) => Math.round((n / count) * (data.length - 1)));
  const shown = active !== null && active < data.length ? active : last;

  function move(event: PointerEvent<SVGSVGElement>) {
    const left = event.currentTarget.getBoundingClientRect().left;
    const ratio = (event.clientX - left - MARGIN.left) / inner.width;
    onActive(Math.max(0, Math.min(last, Math.round(ratio * (data.length - 1)))));
  }
  function key(event: KeyboardEvent) {
    const step = event.key === "ArrowLeft" ? -1 : event.key === "ArrowRight" ? 1 : 0;
    if (!step) return;
    event.preventDefault();
    onActive(Math.max(0, Math.min(last, shown + step)));
  }

  return <div className="chart-block">
    <div className="chart-head">
      <h3>{title}</h3>
      {readout && <div className="chart-readout">
        <span className="chart-date">{formatDate(data[shown].date)}</span>
        {series.map((s, n) => <span key={s.key}><i className={s.type === "bar" ? "key-bar" : "key-line"} style={{ background: colorOf(n) }} />{s.label} <b>{formatValue(number(shown, s.key), s.kind)}</b></span>)}
      </div>}
    </div>
    <div ref={box} className="chart-box">
      <svg className="quant-chart" width={width} height={height} tabIndex={0} role="img"
        aria-label={title + ". Use the left and right arrow keys to read values by date."}
        onPointerMove={move} onPointerLeave={() => onActive(null)} onKeyDown={key} onBlur={() => onActive(null)}>
        {ticks.map((tick) => <g key={tick}>
          <line className="grid-line" x1={MARGIN.left} x2={width - MARGIN.right} y1={y(tick)} y2={y(tick)} />
          <text className="axis-text" x={MARGIN.left - 8} y={y(tick) + 3} textAnchor="end">{compact(tick)}</text>
        </g>)}
        {dateTicks.map((i, n) => <text key={n} className="axis-text" x={x(i)} y={height - 5} textAnchor={n === 0 ? "start" : n === dateTicks.length - 1 ? "end" : "middle"}>
          {new Date(data[i].date + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "2-digit" })}
        </text>)}
        {(zero || hasBars) && low <= 0 && <line className="zero-line" x1={MARGIN.left} x2={width - MARGIN.right} y1={y(0)} y2={y(0)} />}
        {series.map((s, n) => s.type === "bar"
          ? data.map((point, i) => {
            const value = number(i, s.key);
            if (value === null) return null;
            const size = Math.max(1, (inner.width / data.length) * 0.65);
            return <rect key={point.date} x={x(i) - size / 2} width={size} y={Math.min(y(value), y(0))} height={Math.max(0.5, Math.abs(y(value) - y(0)))} fill={colorOf(n)} opacity={0.75} />;
          })
          : <path key={s.key} d={path(s.key)} fill="none" stroke={colorOf(n)} strokeWidth={2} strokeLinejoin="round"
            strokeDasharray={s.dashed ? "5 4" : undefined} opacity={s.faded ? 0.18 : 1} />)}
        {until !== undefined && active === null && series.map((s, n) => {
          const value = number(last, s.key);
          return value === null || s.faded ? null : <circle key={s.key} cx={x(last)} cy={y(value)} r={4} fill={colorOf(n)} className="cross-dot" />;
        })}
        {markers.filter((m) => m.index <= last).map((m, n) => {
          const value = number(m.index, m.key);
          if (value === null) return null;
          const cx = x(m.index), cy = y(value), d = m.side === "BUY" ? 1 : -1;
          return <path key={n} className={"trade-mark " + (m.side === "BUY" ? "is-buy" : "is-sell")} d={`M${cx},${cy + 5 * d} l4,${7 * d} h-8 Z`} />;
        })}
        {guides.map((guide) => <g key={guide.label}>
          <line className="guide-line" x1={MARGIN.left} x2={width - MARGIN.right} y1={y(guide.value)} y2={y(guide.value)} />
          <text className="axis-text guide-text" x={width - MARGIN.right} y={y(guide.value) - 4} textAnchor="end">{guide.label} {compact(guide.value)}</text>
        </g>)}
        {active !== null && active < data.length && <>
          <line className="cross-line" x1={x(active)} x2={x(active)} y1={MARGIN.top} y2={height - MARGIN.bottom} />
          {series.map((s, n) => {
            const value = number(active, s.key);
            return value === null || s.type === "bar" ? null : <circle key={s.key} cx={x(active)} cy={y(value)} r={4} fill={colorOf(n)} className="cross-dot" opacity={s.faded ? 0.3 : 1} />;
          })}
        </>}
      </svg>
    </div>
  </div>;
}
