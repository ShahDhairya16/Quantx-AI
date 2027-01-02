import { useEffect, useRef, useState } from "react";
import { getJson, postJson } from "../api";
import { Chart } from "./Chart";
import { errorMessage, formatDate, formatValue } from "./format";
import { ErrorNotice, SignalBadge } from "./Parts";
import type { Backtest, Execution, StockDetail } from "./types";

const RANGES = [{ days: 60, label: "3M" }, { days: 125, label: "6M" }, { days: 250, label: "1Y" }, { days: 500, label: "2Y" }];

export function StockPanel({ strategyKey, symbol, execution, onClose }: {
  strategyKey: string; symbol: string; execution: Execution; onClose: () => void;
}) {
  const [data, setData] = useState<StockDetail | null>(null);
  const [error, setError] = useState("");
  const [days, setDays] = useState(125);
  const [active, setActive] = useState<number | null>(null);
  const [showTable, setShowTable] = useState(false);
  const panel = useRef<HTMLElement>(null);

  useEffect(() => { panel.current?.scrollIntoView({ behavior: "smooth", block: "start" }); }, [symbol]);

  useEffect(() => {
    let current = true;
    setActive(null);
    getJson<StockDetail>("/api/v1/strategies/" + strategyKey + "/stock/" + encodeURIComponent(symbol) + "?execution_id=" + execution.execution_id + "&days=" + days)
      .then((result) => { if (current) { setData(result); setError(""); } })
      .catch((reason) => { if (current) { setData(null); setError(errorMessage(reason, "Could not load this stock.")); } });
    return () => { current = false; };
  }, [strategyKey, symbol, execution.execution_id, days]);

  const column = (key: string) => data?.columns.find((item) => item.key === key);
  const label = (key: string) => column(key)?.label ?? key;
  const kind = (key: string) => column(key)?.kind ?? "number";

  return <section className="panel stock-panel" ref={panel} aria-busy={!data && !error}>
    <div className="panel-heading">
      <div><h2>{symbol}{data && <small>{data.company}</small>}</h2></div>
      <div className="heading-actions">
        <div className="segmented" role="group" aria-label="Chart range">
          {RANGES.map((range) => <button key={range.days} className={days === range.days ? "selected" : ""} aria-pressed={days === range.days} onClick={() => setDays(range.days)}>{range.label}</button>)}
        </div>
        <button className="button-quiet" onClick={onClose}>Close</button>
      </div>
    </div>
    {error && <ErrorNotice title={symbol + " could not be analysed"} message={error} />}
    {!data && !error && <div className="skeleton chart-skeleton" />}
    {data && data.symbol === symbol && <>
      <div className="stock-summary">
        <div><span>Price</span><strong>{formatValue(data.latest.close, "price")}</strong><small>{formatDate(data.market_data_date)}</small></div>
        <div><span>{data.score_label}</span><strong>{formatValue(data.latest.score, "number")}</strong><small>{data.rank ? "Rank " + data.rank + " of " + execution.successful_stocks : "Not ranked"}</small></div>
        <div><span>Signal</span><SignalBadge signal={data.latest.signal} /><small>{data.latest.signal_label}</small></div>
      </div>
      {data.warnings.map((warning) => <div key={warning} className="assumption-line">{warning}</div>)}
      <div className="stock-layout">
        <div>
          <Chart title={data.adjusted_prices ? "Adjusted price (₹)" : "Price (₹)"} height={300} data={data.series} active={active} onActive={setActive}
            series={[{ key: "close", label: "Close", kind: "price" }, ...data.price_overlays.map((key) => ({ key, label: label(key), kind: kind(key) }))]} />
          {data.panels.map((item) => <Chart key={item.title} title={item.title} data={data.series} guides={item.guides} zero={item.zero} active={active} onActive={setActive}
            series={[...item.lines.map((key) => ({ key, label: label(key), kind: kind(key) })), ...item.bars.map((key) => ({ key, label: label(key), kind: kind(key), type: "bar" as const }))]} />)}
          <button className="text-button" aria-expanded={showTable} onClick={() => setShowTable(!showTable)}>{showTable ? "Hide daily values" : "Show daily values"}</button>
          {showTable && <div className="table-wrap quant-table daily-table"><table>
            <thead><tr><th>Date</th><th className="numeric">Close</th>{data.columns.map((item) => <th key={item.key} className={item.kind === "text" ? "" : "numeric"}>{item.label}</th>)}</tr></thead>
            <tbody>{[...data.series].reverse().map((point) => <tr key={point.date}><td>{formatDate(point.date)}</td><td className="numeric">{formatValue(point.close, "price")}</td>{data.columns.map((item) => <td key={item.key} className={item.kind === "text" ? "" : "numeric"}>{formatValue(point[item.key], item.kind)}</td>)}</tr>)}</tbody>
          </table></div>}
        </div>
        <aside>
          <h3>Latest values</h3>
          <dl className="value-list">{data.columns.map((item) => <div key={item.key}><dt>{item.label}</dt><dd>{formatValue(data.latest[item.key], item.kind)}</dd></div>)}</dl>
          <h3>Signal changes</h3>
          {data.signal_history.length === 0 && <p className="small-muted">The signal did not change in this period.</p>}
          <ol className="signal-list">{data.signal_history.slice(0, 12).map((item) => <li key={item.date}><SignalBadge signal={item.signal} /><div>{item.signal_label}<small>{formatDate(item.date)} at {formatValue(item.close, "price")}</small></div></li>)}</ol>
        </aside>
      </div>
      <BacktestBox key={symbol} strategyKey={strategyKey} symbol={symbol} execution={execution} />
    </>}
  </section>;
}

function BacktestBox({ strategyKey, symbol, execution }: { strategyKey: string; symbol: string; execution: Execution }) {
  const end = execution.market_data_date ?? new Date().toISOString().slice(0, 10);
  const [start, setStart] = useState(() => {
    const day = new Date(end + "T00:00:00Z");
    day.setUTCFullYear(day.getUTCFullYear() - 1);
    return day.toISOString().slice(0, 10);
  });
  const [result, setResult] = useState<Backtest | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [active, setActive] = useState<number | null>(null);

  async function simulate() {
    setBusy(true);
    setError("");
    try {
      setResult(await postJson<Backtest>("/api/v1/strategies/" + strategyKey + "/backtest", {
        symbol, start_date: start, end_date: end, parameters: execution.parameters,
      }));
    } catch (reason) {
      setResult(null);
      setError(errorMessage(reason, "The backtest failed."));
    } finally {
      setBusy(false);
    }
  }

  const s = result?.summary;
  const stats: Array<[string, string]> = s ? [
    ["Total return", formatValue(s.total_return_pct, "percent")], ["CAGR", formatValue(s.cagr_pct, "percent")],
    ["Max drawdown", formatValue(s.max_drawdown_pct, "percent")], ["Sharpe ratio", formatValue(s.sharpe_ratio, "number")],
    ["Win rate", formatValue(s.win_rate_pct, "percent")], ["Trades", String(s.trade_count)],
    ["Average per trade", formatValue(s.average_profit_per_trade, "price")], ["Profit factor", formatValue(s.profit_factor, "number")],
  ] : [];

  return <div className="backtest-box">
    <div className="panel-heading">
      <div><h3>Backtest {symbol}</h3><p className="small-muted">Long only, ₹10,00,000, next-open fills, 15 bps cost and 5 bps slippage per side.</p></div>
      <div className="heading-actions">
        <label>From <input type="date" value={start} max={end} min="2010-01-01" onChange={(event) => setStart(event.target.value)} /></label>
        <button className="button-quiet" onClick={simulate} disabled={busy || !start}>{busy ? "Running…" : "Run backtest"}</button>
      </div>
    </div>
    {error && <ErrorNotice title="Backtest not available" message={error} />}
    {result && <>
      <dl className="backtest-stats">{stats.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
      <Chart title="Account value (₹)" data={result.equity_curve} active={active} onActive={setActive} series={[{ key: "equity", label: "Account value", kind: "price" }]} />
      {result.trades.length > 0 && <div className="table-wrap quant-table daily-table"><table>
        <thead><tr><th>Entry</th><th>Exit</th><th className="numeric">Buy</th><th className="numeric">Sell</th><th className="numeric">Quantity</th><th className="numeric">Net P&amp;L</th><th className="numeric">Return</th><th>Exit reason</th></tr></thead>
        <tbody>{result.trades.map((trade) => <tr key={trade.entry_date}><td>{formatDate(trade.entry_date)}</td><td>{formatDate(trade.exit_date)}</td><td className="numeric">{formatValue(trade.entry_price, "price")}</td><td className="numeric">{formatValue(trade.exit_price, "price")}</td><td className="numeric">{trade.quantity}</td><td className={"numeric " + (trade.net_pnl >= 0 ? "up" : "down")}>{formatValue(trade.net_pnl, "price")}</td><td className="numeric">{formatValue(trade.return_pct, "percent")}</td><td>{trade.exit_reason}</td></tr>)}</tbody>
      </table></div>}
      {[...result.warnings, result.disclaimer].map((text) => <div key={text} className="assumption-line">{text}</div>)}
    </>}
  </div>;
}
