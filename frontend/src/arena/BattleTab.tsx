import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { getJson, postJson } from "../api";
import { errorMessage, formatDate } from "../strategies/format";
import { ErrorNotice, UniversePicker } from "../strategies/Parts";
import type { UniverseId } from "../strategies/types";
import { BattleView } from "./BattleView";
import type { ArenaInfo, Battle, BattleHeader } from "./types";

const BASE = "/api/v1/arena/battles";
const wait = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms));

function monthsAgo(months: number): string {
  const day = new Date();
  day.setMonth(day.getMonth() - months);
  return day.toISOString().slice(0, 10);
}

const PERIODS = [{ months: 3, label: "3 months" }, { months: 6, label: "6 months" }, { months: 12, label: "1 year" }];

export function BattleTab({ info }: { info: ArenaInfo }) {
  const [battle, setBattle] = useState<Battle | null>(null);
  const [history, setHistory] = useState<BattleHeader[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState("");
  const [running, setRunning] = useState<{ stage: string; share: number } | null>(null);
  const [universe, setUniverse] = useState<UniverseId>("NIFTY50");
  const [start, setStart] = useState(() => monthsAgo(12));
  const [end, setEnd] = useState("");
  const [slots, setSlots] = useState("10");
  const [capital, setCapital] = useState("1000000");
  const [chosen, setChosen] = useState(() => info.strategies.map((item) => item.key));
  const mounted = useRef(true);

  const loadHistory = useCallback(async () => {
    const result = await getJson<{ battles: BattleHeader[] }>(BASE + "?limit=12");
    if (mounted.current) setHistory(result.battles.filter((item) => item.status === "COMPLETED"));
  }, []);

  useEffect(() => {
    mounted.current = true;
    Promise.all([getJson<Battle | null>(BASE + "/latest"), loadHistory()])
      .then(([latest]) => { if (mounted.current) setBattle(latest); })
      .catch((reason) => { if (mounted.current) setError(errorMessage(reason, "Could not load your battles.")); })
      .finally(() => { if (mounted.current) setLoaded(true); });
    return () => { mounted.current = false; };
  }, [loadHistory]);

  async function open(id: string) {
    setError("");
    try {
      setBattle(await getJson<Battle>(BASE + "/" + id));
    } catch (reason) {
      setError(errorMessage(reason, "Could not open this battle."));
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setRunning({ stage: "Starting", share: 0 });
    try {
      let state: BattleHeader = await postJson<BattleHeader>(BASE, {
        universe, start_date: start, end_date: end || null, max_positions: Number(slots), capital: Number(capital), contestants: chosen,
      });
      while (state.status === "RUNNING") {
        await wait(1000);
        if (!mounted.current) return;
        state = await getJson<BattleHeader>(BASE + "/" + state.battle_id);
        setRunning({ stage: state.stage ?? "Finishing", share: state.total_steps ? state.processed_steps / state.total_steps : 0 });
      }
      if (state.status === "FAILED") throw new Error(state.error ?? "The battle failed.");
      await open(state.battle_id);
      await loadHistory();
    } catch (reason) {
      if (mounted.current) setError(errorMessage(reason, "The battle could not run."));
    } finally {
      if (mounted.current) setRunning(null);
    }
  }

  return <>
    <form className="panel battle-form" onSubmit={submit}>
      <div className="battle-fields">
        <UniversePicker value={universe} onChange={setUniverse} disabled={running !== null} />
        <div className="segmented" role="group" aria-label="Period">
          {PERIODS.map((period) => {
            const on = start === monthsAgo(period.months) && end === "";
            return <button key={period.months} type="button" className={on ? "selected" : ""} aria-pressed={on} onClick={() => { setStart(monthsAgo(period.months)); setEnd(""); }}>{period.label}</button>;
          })}
        </div>
        <label>From<input type="date" required min="2012-01-01" value={start} onChange={(event) => setStart(event.target.value)} /></label>
        <label>To<input type="date" value={end} min={start} onChange={(event) => setEnd(event.target.value)} aria-describedby="to-hint" /></label>
        <label>Stocks each<input type="number" required min={1} max={20} value={slots} onChange={(event) => setSlots(event.target.value)} /></label>
        <label>Money each (₹)<input type="number" required min={100000} max={100000000} step={1} value={capital} onChange={(event) => setCapital(event.target.value)} /></label>
        <button className="button-primary" type="submit" disabled={running !== null || chosen.length < 2}>{running ? running.stage + "…" : "Start battle"}</button>
      </div>
      <div className="contestant-picks" role="group" aria-label="Contestants">
        {info.strategies.map((item) => <label key={item.key}><input type="checkbox" checked={chosen.includes(item.key)}
          onChange={(event) => setChosen(event.target.checked ? [...chosen, item.key] : chosen.filter((key) => key !== item.key))} />{item.name}</label>)}
      </div>
      <small id="to-hint" className="form-hint">{chosen.length < 2 ? "Choose at least two contestants." : "Leave “To” empty to fight up to the latest close. Strategies use their default settings."}</small>
      {running && <div className="run-progress" role="progressbar" aria-label={running.stage} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(running.share * 100)}><i style={{ width: running.share * 100 + "%" }} /></div>}
    </form>
    {error && <ErrorNotice title="Battle not available" message={error} />}
    {!loaded && <div className="panel skeleton table-skeleton" aria-busy="true" />}
    {loaded && !battle && !error && <div className="panel empty-state"><h2>No battles yet</h2><p>Pick a universe and period, then start one. The first battle may need a few minutes to download prices; after that it takes seconds.</p></div>}
    {battle && <BattleView key={battle.battle_id} battle={battle} />}
    {history.length > 1 && <section className="panel battle-history"><h2>Your battles</h2><ul>
      {history.map((item) => <li key={item.battle_id}><button onClick={() => void open(item.battle_id)} aria-current={battle?.battle_id === item.battle_id}>
        <b>{item.winner ?? "No winner"}</b><span>{item.parameters.universe === "NIFTY50" ? "NIFTY 50" : "NIFTY 200"}</span><span>{formatDate(item.start_date)} to {formatDate(item.end_date)}</span>
      </button></li>)}
    </ul></section>}
  </>;
}
