import { useCallback, useEffect, useMemo, useState } from "react";
import { getJson, postJson } from "../api";
import { Chart } from "../strategies/Chart";
import { errorMessage, formatDate, formatValue } from "../strategies/format";
import { ErrorNotice, UniversePicker } from "../strategies/Parts";
import type { UniverseId } from "../strategies/types";
import { ScoreBar, ScoreKey } from "./BattleView";
import { CONTESTANT_COLORS } from "./colors";
import { HoldingsTable, TradesTable } from "./Tables";
import type { AgentOrder, ArenaInfo, Decision, Season } from "./types";

const BASE = "/api/v1/arena/season";

export function SeasonTab({ info }: { info: ArenaInfo }) {
  const [season, setSeason] = useState<Season | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setSeason(await getJson<Season | null>(BASE));
    } catch (reason) {
      setError(errorMessage(reason, "Could not load the AI season."));
    } finally {
      setLoaded(true);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const deciding = season?.run_status === "RUNNING";
  useEffect(() => {
    if (!deciding) return;
    const timer = window.setInterval(() => void load(), 2000);
    return () => window.clearInterval(timer);
  }, [deciding, load]);

  async function act(path: string, body: unknown = {}) {
    setBusy(true);
    setError("");
    try {
      await postJson(BASE + path, body);
    } catch (reason) {
      setError(errorMessage(reason, "The request failed."));
    }
    await load();
    setBusy(false);
  }

  if (!loaded) return <div className="panel skeleton table-skeleton" aria-busy="true" />;
  return <>
    {error && <ErrorNotice title="Request not completed" message={error} />}
    {(!season || season.status === "ENDED") && <SeasonSetup info={info} busy={busy} again={season !== null} onStart={(universe, agents) => void act("", { universe, agents })} />}
    {season && <SeasonView season={season} info={info} busy={busy || deciding} onDecide={() => void act("/decide")} onEnd={() => void act("/end")} />}
  </>;
}

function SeasonSetup({ info, busy, again, onStart }: { info: ArenaInfo; busy: boolean; again: boolean; onStart: (universe: UniverseId, agents: string[]) => void }) {
  const [universe, setUniverse] = useState<UniverseId>("NIFTY50");
  const ready = info.providers.filter((item) => item.connected).map((item) => item.key);
  const [chosen, setChosen] = useState(ready);
  return <section className="panel season-setup">
    <h2>{again ? "Start another season" : "Start an AI season"}</h2>
    <p>Each model gets ₹10,00,000 of paper money, the same NSE closing data and the same limits. It decides once a day and explains every trade. Results start from today, because models may already know past prices.</p>
    <div className="provider-list">
      {info.providers.map((item) => <label key={item.key} className={item.connected ? "" : "is-off"}>
        <input type="checkbox" disabled={!item.connected} checked={chosen.includes(item.key)} onChange={(event) => setChosen(event.target.checked ? [...chosen, item.key] : chosen.filter((key) => key !== item.key))} />
        <i className="swatch" style={{ color: CONTESTANT_COLORS[item.key] }} />
        <div><b>{item.name}</b><span className="plan-label">{item.free_plan ? "Free plan" : "Paid"}</span><code>{item.model}</code><small>{item.connected ? "Connected" : <>Not connected. Add <code>{item.key_variable}</code> to backend/.env and restart the backend.</>}</small></div>
      </label>)}
    </div>
    <div className="heading-actions">
      <UniversePicker value={universe} onChange={setUniverse} disabled={busy} />
      <button className="button-primary" disabled={busy || chosen.length === 0} onClick={() => onStart(universe, chosen)}>Start season</button>
    </div>
    <div className="assumption-line">Each decision is one request per model per day. Free plans allow far more than that; paid models are billed by their provider.</div>
  </section>;
}

function SeasonView({ season, info, busy, onDecide, onEnd }: { season: Season; info: ArenaInfo; busy: boolean; onDecide: () => void; onEnd: () => void }) {
  const [active, setActive] = useState<number | null>(null);
  const [focus, setFocus] = useState(season.agents[0]?.key ?? "");
  const [confirming, setConfirming] = useState(false);
  const { dates, contestants } = season;
  const nameOf = (key: string) => season.agents.find((item) => item.key === key)?.name ?? "Equal-weight market";
  const data = useMemo(() => dates.map((date, i) => ({
    date, ...Object.fromEntries(contestants.map((item) => [item.key, (item.equity[i] / item.equity[0] - 1) * 100])),
  }) as { date: string } & Record<string, number | string>), [contestants, dates]);
  const days = useMemo(() => [...new Set(season.agents.flatMap((agent) => agent.decisions.map((item) => item.market_date)))].sort().reverse(), [season.agents]);
  const focused = contestants.find((item) => item.key === focus);
  const scored = contestants.some((item) => item.score);

  return <>
    <section className="panel season-head">
      <div>
        <h2>{season.status === "ACTIVE" ? "Season in progress" : "Season ended"}</h2>
        <p className="small-muted">{season.universe === "NIFTY50" ? "NIFTY 50" : "NIFTY 200"}, {season.start_date ? "since " + formatDate(season.start_date) : "waiting for the first decisions"}{dates.length > 1 && ", " + (dates.length - 1) + " trading days"}</p>
      </div>
      {season.status === "ACTIVE" && <div className="heading-actions">
        {confirming
          ? <><span className="small-muted">End this season for good?</span><button className="button-quiet" onClick={() => { setConfirming(false); onEnd(); }} disabled={busy}>End season</button><button className="button-quiet" onClick={() => setConfirming(false)}>Keep going</button></>
          : <button className="button-quiet" onClick={() => setConfirming(true)} disabled={busy}>End season</button>}
        <button className="button-primary" onClick={onDecide} disabled={busy}>{season.run_status === "RUNNING" ? season.run_message + "…" : "Get today's decisions"}</button>
      </div>}
      {season.run_message && season.run_status !== "RUNNING" && <div className={"season-message" + (season.run_status === "FAILED" ? " is-failed" : "")} role="status">{season.run_message}</div>}
    </section>

    {contestants.length > 0 && <section className="panel">
      <div className="panel-heading"><h2>Standings</h2></div>
      <div className="table-wrap quant-table"><table>
        <thead><tr><th>Contestant</th><th>Score</th><th className="numeric">Return</th><th className="numeric">Account value</th><th className="numeric">Worst fall</th><th className="numeric">Stocks held</th><th className="numeric">Cash</th><th className="numeric">Closed trades</th></tr></thead>
        <tbody>{contestants.map((item) => <tr key={item.key} className={focus === item.key ? "is-selected" : ""}>
          <td><button className="contestant-link" disabled={item.key === "market"} onClick={() => setFocus(item.key)}><i className={item.key === "market" ? "swatch is-dashed" : "swatch"} style={{ color: CONTESTANT_COLORS[item.key] }} />{nameOf(item.key)}</button></td>
          <td>{item.score ? <ScoreBar score={item.score} rules={info.scoring_rule} /> : <span className="small-muted">{item.key === "market" ? "Reference" : scored ? "Did not trade" : "Too early"}</span>}</td>
          <td className={"numeric " + (item.metrics.total_return_pct > 0 ? "up" : item.metrics.total_return_pct < 0 ? "down" : "")}>{formatValue(item.metrics.total_return_pct, "percent")}</td>
          <td className="numeric">{formatValue(item.metrics.final_equity, "price")}</td><td className="numeric">{formatValue(item.metrics.max_drawdown_pct, "percent")}</td>
          <td className="numeric">{item.key === "market" ? "All" : item.metrics.open_positions}</td><td className="numeric">{formatValue(item.cash_pct, "percent")}</td><td className="numeric">{item.metrics.trade_count}</td>
        </tr>)}</tbody>
      </table></div>
      {scored ? <ScoreKey rules={info.scoring_rule} /> : <div className="assumption-line">Scores appear after {season.sessions_for_score} trading days. Before that, luck decides most of the difference.</div>}
      {contestants.flatMap((item) => item.warnings).filter((text, n, all) => all.indexOf(text) === n).map((text) => <div key={text} className="assumption-line">{text}</div>)}
    </section>}

    {dates.length > 1 && <section className="panel"><Chart title="Return since the start (%)" height={280} data={data} zero active={active} onActive={setActive}
      series={contestants.map((item) => ({ key: item.key, label: nameOf(item.key), kind: "percent", color: CONTESTANT_COLORS[item.key], dashed: item.key === "market" }))} /></section>}

    {days.length > 0 && <section className="panel"><h2>Decisions</h2>
      {days.map((day) => <div key={day} className="decision-day"><h3>After the close on {formatDate(day)}</h3>
        <div className="decision-grid">{season.agents.map((agent) => {
          const decision = agent.decisions.find((item) => item.market_date === day);
          return <article key={agent.key}><header><i className="swatch" style={{ color: CONTESTANT_COLORS[agent.key] }} /><b>{agent.name}</b><code>{agent.model}</code></header>
            {decision ? <DecisionBody decision={decision} /> : <p className="small-muted">No decision was made.</p>}</article>;
        })}</div></div>)}
    </section>}

    {focused && focused.key !== "market" && dates.length > 1 && <section className="panel contestant-detail">
      <h2>{nameOf(focused.key)}</h2>
      <h3>Holdings</h3><HoldingsTable holdings={focused.open_positions} />
      <h3>Closed trades</h3><TradesTable trades={focused.trades} />
    </section>}
    <div className="assumption-line arena-note">{season.disclaimer}</div>
  </>;
}

function DecisionBody({ decision }: { decision: Decision }) {
  if (decision.status === "FAILED") return <p className="decision-error">{decision.error_detail}</p>;
  return <>
    {decision.outlook && <p>{decision.outlook}</p>}
    {decision.orders.length === 0 && <p className="small-muted">No trades today.</p>}
    <OrderList orders={decision.orders} />
    {decision.rejected.length > 0 && <details className="failures"><summary>{decision.rejected.length} {decision.rejected.length === 1 ? "order" : "orders"} refused by the rules</summary><OrderList orders={decision.rejected} /></details>}
    {decision.output_tokens !== null && <small className="small-muted">{((decision.input_tokens ?? 0) + decision.output_tokens).toLocaleString("en-IN")} tokens{decision.latency_ms !== null && ", " + (decision.latency_ms / 1000).toFixed(1) + " s"}</small>}
  </>;
}

function OrderList({ orders }: { orders: AgentOrder[] }) {
  return <ul className="trade-feed">{orders.map((order, n) => <li key={order.symbol + n}>
    <b className={order.action === "BUY" ? "up" : "down"}>{order.action === "BUY" ? "▲ Buy" : order.action === "SELL" ? "▼ Sell" : order.action}</b>
    <div><strong>{order.symbol}</strong> {order.weight_pct !== null && <span>{order.weight_pct}% of account</span>}<small>{order.problem ? order.problem + ". " : ""}{order.reason}</small></div>
  </li>)}</ul>;
}
