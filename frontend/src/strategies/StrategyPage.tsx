import { useCallback, useEffect, useState } from "react";
import { getJson } from "../api";
import { PageHeading } from "../ui";
import { ConfigPanel } from "./ConfigPanel";
import { errorMessage, formatDate, formatTimestamp, formatValue } from "./format";
import { ErrorNotice, SignalSplit, UniversePicker } from "./Parts";
import { RankingTable } from "./RankingTable";
import { ReportPanel } from "./ReportPanel";
import { StockPanel } from "./StockPanel";
import type { StrategyOverview, UniverseId } from "./types";
import { progressText, useRun } from "./useRun";

export function StrategyPage({ strategyKey, universe, setUniverse }: { strategyKey: string; universe: UniverseId; setUniverse: (value: UniverseId) => void }) {
  const [data, setData] = useState<StrategyOverview | null>(null);
  const [loadError, setLoadError] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const { run, progress, error } = useRun();

  const load = useCallback(async () => {
    try {
      setData(await getJson<StrategyOverview>("/api/v1/strategies/" + strategyKey + "?universe=" + universe));
      setVersion((value) => value + 1);
      setLoadError("");
    } catch (reason) {
      setLoadError(errorMessage(reason, "Could not load this strategy."));
    }
  }, [strategyKey, universe]);

  useEffect(() => { setSelected(null); void load(); }, [load]);

  async function calculate(force: boolean) {
    await run(strategyKey, universe, force);
    await load();
  }

  const back = <a className="back-link" href="#/strategies">← All strategies</a>;
  if (!data) return <>{back}{loadError ? <ErrorNotice title="Strategy not available" message={loadError} /> : <div className="panel skeleton table-skeleton" aria-busy="true" />}</>;

  const latest = data.latest;
  const strongest = data.metrics?.strongest;
  return <>
    {back}
    <PageHeading eyebrow={"MARKET " + data.market.status + " · " + data.market.prices.toUpperCase()} title={data.name} subtitle={data.description}
      action={<div className="heading-actions">
        <UniversePicker value={universe} onChange={setUniverse} disabled={progress !== null} />
        <button className="button-primary" onClick={() => void calculate(latest !== null)} disabled={progress !== null}>{progress ? progressText(progress) : latest ? "Recalculate" : "Run strategy"}</button>
      </div>} />
    {progress && progress.total > 0 && <div className="run-progress" role="progressbar" aria-label="Loading prices" aria-valuemin={0} aria-valuemax={progress.total} aria-valuenow={progress.done}><i style={{ width: (progress.done / progress.total) * 100 + "%" }} /></div>}
    {loadError && <ErrorNotice title="Could not refresh" message={loadError} />}
    {error && <ErrorNotice title="The run did not finish" message={error} />}

    {latest ? <>
      <section className="panel metrics-panel">
        <div className="metric-main">
          <span>Strongest by {data.score_label}</span>
          {strongest && <><strong>{strongest.symbol}</strong><small>{formatValue(strongest.score, "number")} · {strongest.signal_label}</small></>}
        </div>
        <div className="metric-split"><div className="quant-count"><strong>{latest.successful_stocks}</strong> stocks analysed</div><SignalSplit bullish={latest.bullish} neutral={latest.neutral} bearish={latest.bearish} /></div>
        {data.metrics && data.metrics.averages.length > 0 && <dl className="value-list">{data.metrics.averages.map((item) => <div key={item.label}><dt>{item.label}</dt><dd>{formatValue(item.value, item.kind)}</dd></div>)}</dl>}
        <small className="metric-foot">Calculated {formatTimestamp(latest.calculated_at)} from prices to {latest.market_data_date && formatDate(latest.market_data_date)}. {latest.adjusted_prices ? "Adjusted prices." : "Prices are not adjusted for splits and bonuses."}</small>
      </section>
      <ReportPanel strategyKey={strategyKey} executionId={latest.execution_id} />
      {latest.failures.length > 0 && <details className="panel failures"><summary>{latest.failures.length} {latest.failures.length === 1 ? "stock was" : "stocks were"} not ranked</summary>
        <ul>{latest.failures.map((item) => <li key={item.symbol}><b>{item.symbol}</b> {item.error}</li>)}</ul></details>}
      {selected && <StockPanel strategyKey={strategyKey} symbol={selected} execution={latest} onClose={() => setSelected(null)} />}
      <RankingTable key={latest.execution_id} strategyKey={strategyKey} executionId={latest.execution_id} selected={selected} onSelect={setSelected} />
    </> : !progress && <div className="panel empty-state"><h2>No results for {universe === "NIFTY50" ? "NIFTY 50" : "NIFTY 200"} yet</h2><p>The first run downloads about three years of prices. Without a TejHQ key that takes around {universe === "NIFTY50" ? "two minutes" : "seven minutes"}; later runs take seconds.</p></div>}

    <div className="strategy-foot">
      <ConfigPanel key={version} strategyKey={strategyKey} configuration={data.configuration} busy={progress !== null} onSaved={() => void calculate(false)} />
      <section className="panel"><h2>How it is calculated</h2><ol className="method-list">{data.methodology.map((step) => <li key={step}>{step}</li>)}</ol></section>
    </div>
    <div className="assumption-line">{data.disclaimer}</div>
  </>;
}
