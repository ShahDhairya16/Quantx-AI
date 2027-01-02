import { DIRECTIONS } from "./format";
import type { Direction, UniverseId } from "./types";

export function SignalBadge({ signal }: { signal: Direction }) {
  const item = DIRECTIONS[signal];
  return <span className={"signal " + item.className}><span aria-hidden="true">{item.icon}</span> {item.label}</span>;
}

export function ErrorNotice({ title, message }: { title: string; message: string }) {
  return <div className="notice warning-notice" role="alert"><span className="notice-icon">!</span><div><strong>{title}</strong><span>{message}</span></div></div>;
}

export function UniversePicker({ value, onChange, disabled }: { value: UniverseId; onChange: (value: UniverseId) => void; disabled?: boolean }) {
  return <div className="segmented" role="group" aria-label="Universe">
    {(["NIFTY50", "NIFTY200"] as const).map((id) => (
      <button key={id} className={value === id ? "selected" : ""} aria-pressed={value === id} disabled={disabled} onClick={() => onChange(id)}>
        {id === "NIFTY50" ? "NIFTY 50" : "NIFTY 200"}
      </button>
    ))}
  </div>;
}

/** Bullish, neutral and bearish counts as one proportional bar with its numbers. */
export function SignalSplit({ bullish, neutral, bearish }: { bullish: number; neutral: number; bearish: number }) {
  return <div className="signal-split">
    <div className="split-bar" aria-hidden="true">
      {bullish > 0 && <i className="split-bull" style={{ flexGrow: bullish }} />}
      {neutral > 0 && <i className="split-neutral" style={{ flexGrow: neutral }} />}
      {bearish > 0 && <i className="split-bear" style={{ flexGrow: bearish }} />}
    </div>
    <dl>
      <div><dt>▲ Bullish</dt><dd>{bullish}</dd></div>
      <div><dt>● Neutral</dt><dd>{neutral}</dd></div>
      <div><dt>▼ Bearish</dt><dd>{bearish}</dd></div>
    </dl>
  </div>;
}
