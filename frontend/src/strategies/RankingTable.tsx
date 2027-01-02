import { useEffect, useState } from "react";
import { getJson } from "../api";
import { errorMessage, formatValue } from "./format";
import { ErrorNotice, SignalBadge } from "./Parts";
import type { Direction, Rankings } from "./types";

const PAGE_SIZE = 20;
type Sort = { key: string; descending: boolean };

export function RankingTable({ strategyKey, executionId, selected, onSelect }: {
  strategyKey: string; executionId: string; selected: string | null; onSelect: (symbol: string) => void;
}) {
  const [data, setData] = useState<Rankings | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [signal, setSignal] = useState<Direction | "">("");
  const [sort, setSort] = useState<Sort>({ key: "rank", descending: false });

  useEffect(() => {
    const timer = window.setTimeout(() => { setSearch(typed); setPage(1); }, 300);
    return () => window.clearTimeout(timer);
  }, [typed]);

  useEffect(() => {
    let current = true;
    const query = new URLSearchParams({
      execution_id: executionId, page: String(page), page_size: String(PAGE_SIZE), sort: sort.key,
      order: sort.descending ? "desc" : "asc", search,
    });
    if (signal) query.set("signal", signal);
    setLoading(true);
    getJson<Rankings>("/api/v1/strategies/" + strategyKey + "/rankings?" + query)
      .then((result) => { if (current) { setData(result); setError(""); } })
      .catch((reason) => { if (current) setError(errorMessage(reason, "Could not load the rankings.")); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [strategyKey, executionId, page, search, signal, sort]);

  if (error) return <ErrorNotice title="Rankings could not be loaded" message={error} />;
  if (!data) return <div className="panel skeleton table-skeleton" aria-busy="true" />;

  const columns = data.columns.filter((column) => column.in_table && column.label !== data.score_label);
  function header(key: string, label: string, numeric = true) {
    const on = sort.key === key;
    return <th key={key} className={numeric ? "numeric" : ""} aria-sort={on ? (sort.descending ? "descending" : "ascending") : "none"}>
      <button onClick={() => { setSort({ key, descending: on ? !sort.descending : numeric && key !== "rank" }); setPage(1); }}>
        {label}<span aria-hidden="true">{on ? (sort.descending ? " ↓" : " ↑") : ""}</span>
      </button>
    </th>;
  }

  return <section className="panel">
    <div className="panel-heading ranking-tools">
      <h2>Stock rankings</h2>
      <div>
        <input type="search" placeholder="Search symbol or company" aria-label="Search symbol or company" maxLength={60} value={typed} onChange={(event) => setTyped(event.target.value)} />
        <select aria-label="Filter by signal" value={signal} onChange={(event) => { setSignal(event.target.value as Direction | ""); setPage(1); }}>
          <option value="">All signals</option><option value="BULLISH">Bullish</option><option value="NEUTRAL">Neutral</option><option value="BEARISH">Bearish</option>
        </select>
      </div>
    </div>
    <div className={"table-wrap quant-table" + (loading ? " is-loading" : "")}>
      <table>
        <thead><tr>
          {header("rank", "Rank")}{header("symbol", "Stock", false)}{header("price", "Price")}
          {header("score", data.score_label)}{header("signal", "Signal", false)}
          {columns.map((column) => header(column.key, column.label, column.kind !== "text"))}<th className="action-cell"><span className="visually-hidden">Details</span></th>
        </tr></thead>
        <tbody>
          {data.results.map((row) => <tr key={row.symbol} className={selected === row.symbol ? "is-selected" : ""}>
            <td className="numeric">{row.rank}</td>
            <td><b>{row.symbol}</b><small>{row.company}</small></td>
            <td className="numeric">{formatValue(row.price, "price")}</td>
            <td className="numeric score-cell">{formatValue(row.score, "number")}</td>
            <td><SignalBadge signal={row.signal} /><small>{row.signal_label}</small></td>
            {columns.map((column) => <td key={column.key} className={column.kind === "text" ? "" : "numeric"}>{formatValue(row.metrics[column.key], column.kind)}</td>)}
            <td className="action-cell"><button className="button-quiet" onClick={() => onSelect(row.symbol)} aria-label={"Analyse " + row.symbol}>Analyse</button></td>
          </tr>)}
          {data.results.length === 0 && <tr><td colSpan={columns.length + 6}>No stocks match this search and filter.</td></tr>}
        </tbody>
      </table>
    </div>
    <div className="pager">
      <span>{data.total} {data.total === 1 ? "stock" : "stocks"}</span>
      {data.pages > 1 && <div>
        <button className="button-quiet" disabled={page <= 1 || loading} onClick={() => setPage(page - 1)}>Previous</button>
        <span>Page {page} of {data.pages}</span>
        <button className="button-quiet" disabled={page >= data.pages || loading} onClick={() => setPage(page + 1)}>Next</button>
      </div>}
    </div>
  </section>;
}
