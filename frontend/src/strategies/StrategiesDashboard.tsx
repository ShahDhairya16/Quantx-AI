import { useCallback, useEffect, useState } from "react";
import { getJson } from "../api";
import { PageHeading } from "../ui";
import { errorMessage, formatDate, formatTimestamp } from "./format";
import { ErrorNotice, SignalSplit, UniversePicker } from "./Parts";
import type { StrategyList, UniverseId } from "./types";
import { progressText, useRun } from "./useRun";

export function StrategiesDashboard({ universe, setUniverse }: { universe: UniverseId; setUniverse: (value: UniverseId) => void }) {
  const [data, setData] = useState<StrategyList | null>(null);
  const [loadError, setLoadError] = useState("");
  const [runningAll, setRunningAll] = useState(false);
  const { run, progress, error } = useRun();

  const load = useCallback(async () => {
    try {
      setData(await getJson<StrategyList>("/api/v1/strategies?universe=" + universe));
      setLoadError("");
    } catch (reason) {
      setLoadError(errorMessage(reason, "Could not load the strategies."));
    }
  }, [universe]);

  useEffect(() => { void load(); }, [load]);

  async function runAll() {
    if (!data) return;
    setRunningAll(true);
    for (const strategy of data.strategies) {
      const finished = await run(strategy.key, universe);
      if (!finished) break;
      await load();
    }
    setRunningAll(false);
  }

  return <>
    <PageHeading eyebrow="NSE · END-OF-DAY RESEARCH" title="Strategies" subtitle="Seven independent rankings calculated from one shared set of prices."
      action={<div className="heading-actions">
        <UniversePicker value={universe} onChange={setUniverse} disabled={runningAll} />
        <button className="button-primary" onClick={runAll} disabled={!data || runningAll}>{runningAll ? "Running…" : "Run all strategies"}</button>
      </div>} />
    {loadError && <ErrorNotice title="Strategies could not be loaded" message={loadError} />}
    {error && <ErrorNotice title="The run did not finish" message={error} />}
    {!data && !loadError && <div className="quant-grid" aria-busy="true">{Array.from({ length: 7 }, (_, i) => <div key={i} className="quant-card skeleton" />)}</div>}
    {data && <div className="quant-grid">
      {data.strategies.map((strategy) => {
        const latest = strategy.latest;
        const active = progress?.key === strategy.key;
        return <article key={strategy.key} className={"quant-card" + (active ? " is-running" : "")}>
          <h2>{strategy.name}</h2>
          <p>{strategy.description}</p>
          {latest
            ? <><div className="quant-count"><strong>{latest.successful_stocks}</strong> stocks analysed</div><SignalSplit bullish={latest.bullish} neutral={latest.neutral} bearish={latest.bearish} /></>
            : <div className="quant-empty">No results for this universe yet.</div>}
          <footer>
            <small aria-live="polite">{active && progress ? progressText(progress) : latest
              ? <>Calculated {formatTimestamp(latest.calculated_at)}<br />Prices to {latest.market_data_date && formatDate(latest.market_data_date)}</>
              : "Not calculated"}</small>
            <a className="button-quiet" href={"#/strategies/" + strategy.key} aria-label={"View " + strategy.name + " strategy"}>View strategy</a>
          </footer>
        </article>;
      })}
    </div>}
    {data && !data.market.adjusted_prices && <div className="assumption-line">Prices are not adjusted for splits and bonuses because TEJHQ_API_KEY is not set. Stocks with a likely split or bonus are left out of the rankings.</div>}
    {data && <div className="assumption-line">{data.disclaimer}</div>}
  </>;
}
