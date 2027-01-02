import { formatDate, formatValue } from "../strategies/format";
import type { Holding, Trade } from "./types";

const quantity = (value: number) => value.toLocaleString("en-IN", { maximumFractionDigits: 2 });

export function HoldingsTable({ holdings }: { holdings: Holding[] }) {
  if (holdings.length === 0) return <p className="small-muted">Nothing held. The account is in cash.</p>;
  return <div className="table-wrap quant-table"><table>
    <thead><tr><th>Stock</th><th className="numeric">Share of account</th><th className="numeric">Return</th><th>Bought</th><th className="numeric">Buy price</th><th className="numeric">Price</th><th className="numeric">Quantity</th><th>Reason</th></tr></thead>
    <tbody>{holdings.map((item) => <tr key={item.symbol}><td><b>{item.symbol}</b></td><td className="numeric">{formatValue(item.weight_pct, "percent")}</td><td className={"numeric " + (item.return_pct >= 0 ? "up" : "down")}>{formatValue(item.return_pct, "percent")}</td><td>{formatDate(item.entry_date)}</td><td className="numeric">{formatValue(item.entry_price, "price")}</td><td className="numeric">{formatValue(item.price, "price")}</td><td className="numeric">{quantity(item.quantity)}</td><td className="reason-cell">{item.entry_reason}</td></tr>)}</tbody>
  </table></div>;
}

export function TradesTable({ trades }: { trades: Trade[] }) {
  if (trades.length === 0) return <p className="small-muted">No closed trades yet.</p>;
  const sorted = [...trades].sort((a, b) => b.net_pnl - a.net_pnl);
  return <div className="table-wrap quant-table daily-table"><table>
    <thead><tr><th>Stock</th><th className="numeric">Net profit</th><th className="numeric">Return</th><th>Bought</th><th>Sold</th><th className="numeric">Buy price</th><th className="numeric">Sell price</th><th>Why it bought</th><th>Why it sold</th></tr></thead>
    <tbody>{sorted.map((trade) => <tr key={trade.symbol + trade.entry_date}><td><b>{trade.symbol}</b></td><td className={"numeric " + (trade.net_pnl >= 0 ? "up" : "down")}>{formatValue(trade.net_pnl, "price")}</td><td className="numeric">{formatValue(trade.return_pct, "percent")}</td><td>{formatDate(trade.entry_date)}</td><td>{formatDate(trade.exit_date)}</td><td className="numeric">{formatValue(trade.entry_price, "price")}</td><td className="numeric">{formatValue(trade.exit_price, "price")}</td><td className="reason-cell">{trade.entry_reason}</td><td className="reason-cell">{trade.exit_reason}</td></tr>)}</tbody>
  </table></div>;
}
