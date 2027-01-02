import { useMemo, useState } from "react";
import { Chart } from "../strategies/Chart";
import type { ChartMarker } from "../strategies/Chart";
import { formatDate, formatValue } from "../strategies/format";
import { CONTESTANT_COLORS } from "./colors";
import { Standings } from "./Standings";
import { HoldingsTable, TradesTable } from "./Tables";
import type { Battle, Contestant, ScoringRule } from "./types";
import { useReplay } from "./useReplay";

const signed = (value: number) => (value > 0 ? "+" : "") + formatValue(value, "percent");
const tone = (value: number) => value > 0 ? "up" : value < 0 ? "down" : "";

export function BattleView({ battle }: { battle: Battle }) {
  const replay = useReplay(battle.dates.length);
  const [hover, setHover] = useState<number | null>(null);
  const [focus, setFocus] = useState<string | null>(null);
  const { contestants, dates } = battle;
  const market = contestants.find((item) => item.is_benchmark);
  const ranked = contestants.filter((item) => !item.is_benchmark);
  const winner = ranked.find((item) => item.rank === 1);
  const focused = contestants.find((item) => item.key === focus);
  const shown = hover ?? replay.index;

  const data = useMemo(() => dates.map((date, i) => ({
    date, ...Object.fromEntries(contestants.map((item) => [item.key, (item.equity[i] / item.equity[0] - 1) * 100])),
  }) as { date: string } & Record<string, number | string>), [contestants, dates]);

  const events = useMemo(() => {
    const place = new Map(dates.map((date, i) => [date, i]));
    return contestants.filter((item) => !item.is_benchmark).flatMap((item) => [
      ...item.trades.flatMap((trade) => [
        { index: place.get(trade.entry_date) ?? -1, key: item.key, name: item.name, side: "BUY" as const, symbol: trade.symbol, reason: trade.entry_reason },
        { index: place.get(trade.exit_date) ?? -1, key: item.key, name: item.name, side: "SELL" as const, symbol: trade.symbol, reason: trade.exit_reason + ", " + signed(trade.return_pct) },
      ]),
      ...item.open_positions.map((held) => ({ index: place.get(held.entry_date) ?? -1, key: item.key, name: item.name, side: "BUY" as const, symbol: held.symbol, reason: held.entry_reason })),
    ]).sort((a, b) => b.index - a.index);
  }, [contestants, dates]);
  const visible = events.filter((event) => event.index <= shown && (!focus || event.key === focus));
  const markers: ChartMarker[] = focus ? events.filter((event) => event.key === focus) : [];
  const beatMarket = winner && market && winner.metrics.total_return_pct > market.metrics.total_return_pct;

  return <>
    <section className="panel replay-panel">
      <div className="panel-heading">
        <div><h2>{battle.parameters.universe === "NIFTY50" ? "NIFTY 50" : "NIFTY 200"}, {formatDate(battle.start_date)} to {formatDate(battle.end_date)}</h2>
          <p className="small-muted">{battle.stocks} stocks, up to {battle.parameters.max_positions} held at once, ₹{formatValue(battle.parameters.capital, "integer")} each, costs included.</p></div>
      </div>
      <div className="replay-layout">
        <div>
          <Chart title="Return since the start (%)" height={440} data={data} until={replay.index} zero readout={false} active={hover} onActive={setHover} markers={markers}
            series={contestants.map((item) => ({ key: item.key, label: item.name, kind: "percent", color: CONTESTANT_COLORS[item.key], dashed: item.is_benchmark, faded: focus !== null && focus !== item.key && !item.is_benchmark }))} />
          <div className="replay-controls">
            <button className="button-primary" onClick={replay.toggle}>{replay.playing ? "Pause" : replay.index >= replay.last ? "Play replay" : "Resume"}</button>
            <input type="range" min={0} max={replay.last} value={replay.index} aria-label="Replay date" aria-valuetext={formatDate(dates[replay.index])} onChange={(event) => replay.seek(Number(event.target.value))} />
            <div className="segmented" role="group" aria-label="Replay speed">
              {[1, 2, 4].map((value) => <button key={value} className={replay.speed === value ? "selected" : ""} aria-pressed={replay.speed === value} onClick={() => replay.setSpeed(value)}>{value}x</button>)}
            </div>
          </div>
        </div>
        <div className="replay-side">
          <div className="standings-head"><span>{formatDate(dates[shown])}</span><span>Return so far</span></div>
          <Standings focus={focus} onFocus={setFocus} runners={contestants.map((item) => ({ key: item.key, name: item.name, isBenchmark: item.is_benchmark, value: Number(data[shown][item.key]) }))} />
          <h3>{focused && !focused.is_benchmark ? "Trades by " + focused.name : "Latest trades"}</h3>
          <ul className="trade-feed">
            {visible.slice(0, 4).map((event, n) => <li key={event.key + event.symbol + event.side + event.index + n}>
              <b className={event.side === "BUY" ? "up" : "down"}>{event.side === "BUY" ? "▲ Buy" : "▼ Sell"}</b>
              <div><strong>{event.symbol}</strong> {!focus && <span>{event.name}</span>}<small>{formatDate(dates[event.index])}. {event.reason}</small></div>
            </li>)}
            {visible.length === 0 && <li className="small-muted">No trades yet.</li>}
          </ul>
        </div>
      </div>
    </section>

    {winner?.score && <section className="panel winner-panel">
      <div>
        <span className="small-muted">Winner</span>
        <h2>{winner.name}</h2>
        <div className="winner-total"><strong>{winner.score.total.toFixed(1)}</strong> out of 100</div>
        {winner.luck && winner.luck.wins <= winner.luck.starts / 2 && <p className="verdict">Luck played a big part: it won only {winner.luck.wins} of {winner.luck.starts} reruns.</p>}
        <p className={beatMarket ? "verdict up" : "verdict"}>{beatMarket ? "It beat the market." : "It won the contest but did not beat simply holding every stock."}</p>
      </div>
      <div><h3>Why it won</h3><ul className="why-list">{battle.why.map((fact) => <li key={fact}>{fact}</li>)}</ul></div>
    </section>}

    <section className="panel">
      <div className="panel-heading"><h2>Final result</h2></div>
      <div className="table-wrap quant-table"><table>
        <thead><tr><th className="numeric">Rank</th><th>Contestant</th><th>Score</th><th className="numeric">Return</th><th className="numeric">vs market</th><th className="numeric">Worst fall</th><th className="numeric">Sharpe</th><th className="numeric">Won</th><th className="numeric">Closed trades</th><th className="numeric">Wins in 5 starts</th><th className="numeric">Return range</th></tr></thead>
        <tbody>{contestants.map((item) => <ResultRow key={item.key} item={item} market={market} rules={battle.scoring_rule} selected={focus === item.key} onSelect={() => setFocus(focus === item.key ? null : item.key)} />)}</tbody>
      </table></div>
      <ScoreKey rules={battle.scoring_rule} />
      <div className="assumption-line">The market line holds every stock equally from the first day. “Won” counts closed trades only. The last two columns rerun the battle from five start days in a row: a wide range or few wins means luck played a big part.</div>
    </section>

    {focused && !focused.is_benchmark && <section className="panel contestant-detail">
      <div className="panel-heading"><h2>{focused.name}</h2><button className="button-quiet" onClick={() => setFocus(null)}>Close</button></div>
      <p className="small-muted">Paid {formatValue(focused.metrics.fees, "price")} in costs. Averaged {formatValue(focused.weeks.rising.average_pct, "percent")} in weeks the market rose and {formatValue(focused.weeks.falling.average_pct, "percent")} in weeks it fell.</p>
      {focused.warnings.map((text) => <div key={text} className="assumption-line">{text}</div>)}
      <h3>Still held at the end</h3><HoldingsTable holdings={focused.open_positions} />
      <h3>Closed trades</h3><TradesTable trades={focused.trades} />
    </section>}

    {battle.excluded.length > 0 && <details className="panel failures"><summary>{battle.excluded.length} {battle.excluded.length === 1 ? "stock was" : "stocks were"} left out for everyone</summary>
      <ul>{battle.excluded.map((item) => <li key={item.symbol}><b>{item.symbol}</b> {item.error}</li>)}</ul></details>}
    <div className="assumption-line arena-note">{battle.disclaimer}</div>
  </>;
}

function ResultRow({ item, market, rules, selected, onSelect }: { item: Contestant; market?: Contestant; rules: ScoringRule[]; selected: boolean; onSelect: () => void }) {
  const m = item.metrics;
  const gap = market ? m.total_return_pct - market.metrics.total_return_pct : 0;
  return <tr className={selected ? "is-selected" : ""}>
    <td className="numeric">{item.rank ?? "—"}</td>
    <td><button className="contestant-link" disabled={item.is_benchmark} onClick={onSelect}><i className={item.is_benchmark ? "swatch is-dashed" : "swatch"} style={{ color: CONTESTANT_COLORS[item.key] }} />{item.name}</button></td>
    <td>{item.score ? <ScoreBar score={item.score} rules={rules} /> : <span className="small-muted">{item.is_benchmark ? "Reference" : "Did not trade"}</span>}</td>
    <td className={"numeric " + tone(m.total_return_pct)}>{signed(m.total_return_pct)}</td>
    <td className="numeric">{item.is_benchmark ? "—" : signed(gap)}</td>
    <td className="numeric">{formatValue(m.max_drawdown_pct, "percent")}</td>
    <td className="numeric">{formatValue(m.sharpe_ratio, "number")}</td>
    <td className="numeric">{formatValue(m.win_rate_pct, "percent")}</td>
    <td className="numeric">{m.trade_count}</td>
    <td className="numeric">{item.luck ? item.luck.wins : "—"}</td>
    <td className="numeric">{item.luck ? signed(item.luck.low_pct) + " to " + signed(item.luck.high_pct) : "—"}</td>
  </tr>;
}

export function ScoreBar({ score, rules }: { score: NonNullable<Contestant["score"]>; rules: ScoringRule[] }) {
  return <div className="score-bar" title={rules.map((rule) => `${rule.name} ${score[rule.key].toFixed(1)}/${rule.points}`).join(", ")}>
    <b>{score.total.toFixed(1)}</b>
    <span aria-label={rules.map((rule) => `${rule.name} ${score[rule.key].toFixed(1)} of ${rule.points}`).join(", ")} role="img">
      {rules.map((rule) => <i key={rule.key} className={"part-" + rule.key} style={{ width: score[rule.key] + "%" }} />)}
    </span>
  </div>;
}

export function ScoreKey({ rules }: { rules: ScoringRule[] }) {
  return <dl className="score-key">{rules.map((rule) => <div key={rule.key}><dt><i className={"part-" + rule.key} />{rule.name}, up to {rule.points}</dt><dd>{rule.rule}</dd></div>)}</dl>;
}
