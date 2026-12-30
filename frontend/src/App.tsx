import { useEffect, useState } from "react";
import type { ReactNode } from "react";

type Screen = "Overview" | "Market Explorer" | "Strategy Lab" | "Paper Terminal" | "AI vs AI Arena";
type HealthState = "checking" | "online" | "offline";
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ?? "";

const navigation: { label: Screen; short: string }[] = [
  { label: "Overview", short: "01" },
  { label: "Market Explorer", short: "02" },
  { label: "Strategy Lab", short: "03" },
  { label: "Paper Terminal", short: "04" },
  { label: "AI vs AI Arena", short: "05" },
];

const instrumentRows = [
  { symbol: "RELIANCE", name: "Reliance Industries", market: "INDIA", price: "₹1,462.80", change: "+1.24%", positive: true },
  { symbol: "TCS", name: "Tata Consultancy Services", market: "INDIA", price: "₹3,918.25", change: "+0.68%", positive: true },
  { symbol: "NVDA", name: "NVIDIA Corporation", market: "US", price: "$142.36", change: "+2.14%", positive: true },
  { symbol: "AAPL", name: "Apple Inc.", market: "US", price: "$231.72", change: "−0.32%", positive: false },
];

function App() {
  const [screen, setScreen] = useState<Screen>("Overview");
  const [health, setHealth] = useState<HealthState>("checking");
  const [pythonHealth, setPythonHealth] = useState<HealthState>("checking");
  const [market, setMarket] = useState<"INDIA" | "US">("INDIA");

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE_URL}/api/v1/health`)
      .then((response) => {
        if (!response.ok) throw new Error("Backend unavailable");
        return response.json();
      })
      .then((data: { status?: string }) => {
        if (active) setHealth(data.status === "UP" ? "online" : "offline");
      })
      .catch(() => active && setHealth("offline"));
    fetch(`${API_BASE_URL}/api/v1/engine/health`)
      .then((response) => {
        if (!response.ok) throw new Error("Python API unavailable");
        return response.json();
      })
      .then((data: { status?: string }) => {
        if (active) setPythonHealth(data.status === "UP" ? "online" : "offline");
      })
      .catch(() => active && setPythonHealth("offline"));
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#overview" onClick={() => setScreen("Overview")}>
          <span className="brand-mark">Q</span>
          <span><strong>QUANTX</strong><small>AI TRADING LAB</small></span>
        </a>
        <div className="workspace-label">WORKSPACE</div>
        <nav aria-label="Main navigation">
          {navigation.map((item) => (
            <button key={item.label} className={`nav-item ${screen === item.label ? "active" : ""}`} onClick={() => setScreen(item.label)}>
              <span className="nav-index">{item.short}</span><span>{item.label}</span>
              {item.label === "AI vs AI Arena" && <span className="nav-live">LIVE</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="system-card">
            <span className={`status-dot ${health === "online" ? "green" : health === "checking" ? "amber" : "red"}`} />
            <div><strong>{health === "online" ? "Backend connected" : health === "checking" ? "Checking backend" : "Backend offline"}</strong><small>FastAPI backend</small></div>
          </div>
          <div className="user-chip"><div className="avatar">DS</div><div><strong>Dhairya Shah</strong><small>Project workspace</small></div><span className="more">···</span></div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="crumb">QUANTX AI <span>/</span> <strong>{screen}</strong></div>
          <div className="topbar-right"><span className={`service-chip ${pythonHealth}`}><i className={`status-dot ${pythonHealth === "online" ? "green" : pythonHealth === "checking" ? "amber" : "red"}`} /> FASTAPI {pythonHealth === "online" ? "CONNECTED" : pythonHealth === "checking" ? "CHECKING" : "OFFLINE"}</span><span className="replay-pill"><span className="pulse-dot" /> SYNTHETIC DEMO DATA</span><button className="icon-button" aria-label="Notifications">♧<i /></button></div>
        </header>
        <div className="content">
          {screen === "Overview" && <Overview onExplore={() => setScreen("Market Explorer")} onArena={() => setScreen("AI vs AI Arena")} />}
          {screen === "Market Explorer" && <MarketExplorer market={market} setMarket={setMarket} />}
          {screen === "Strategy Lab" && <StrategyLab />}
          {screen === "Paper Terminal" && <PaperTerminal />}
          {screen === "AI vs AI Arena" && <Arena />}
          <footer className="page-footer"><span>QUANTX AI <span className="footer-sep">/</span> EDUCATION & RESEARCH SIMULATOR</span><span>NO REAL ORDERS · DEMO DATA ONLY</span></footer>
        </div>
      </main>
    </div>
  );
}

function PageHeading({ eyebrow, title, subtitle, action }: { eyebrow: string; title: string; subtitle: string; action?: ReactNode }) {
  return <div className="page-heading"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{subtitle}</p></div>{action}</div>;
}

function Overview({ onExplore, onArena }: { onExplore: () => void; onArena: () => void }) {
  return <>
    <PageHeading eyebrow="DEMO SESSION  ·  HISTORICAL REPLAY" title="Command center" subtitle="A clear view of markets, strategies and your simulated portfolio." action={<button className="button-primary" onClick={onArena}><span>▶</span> Open Arena</button>} />
    <div className="notice"><span className="notice-icon">i</span><div><strong>Exhibition preview</strong><span>All values on this screen are synthetic demo data. No live market feed or real orders are connected.</span></div><span className="notice-tag">SIMULATION</span></div>
    <div className="stat-grid">
      <StatCard label="PAPER EQUITY" value="₹10,24,860" delta="+2.49%" positive detail="Demo account · INR" icon="◈" />
      <StatCard label="OPEN POSITIONS" value="04" delta="2 INDIA · 2 US" positive detail="Across two paper accounts" icon="▤" />
      <StatCard label="ACTIVE SIGNALS" value="07" delta="3 BUY · 2 SELL · 2 HOLD" positive detail="From baseline strategies" icon="⌁" />
      <StatCard label="MAX DRAWDOWN" value="−1.82%" delta="WITHIN DEMO LIMIT" positive detail="Risk monitor · 8% threshold" icon="◌" />
    </div>
    <div className="dashboard-grid">
      <section className="panel equity-panel">
        <div className="panel-heading"><div><div className="section-label">PORTFOLIO PERFORMANCE</div><h2>Equity curve</h2></div><div className="period-tabs"><button>1D</button><button className="selected">1W</button><button>1M</button><button>ALL</button></div></div>
        <div className="chart-legend"><span><i className="legend-line teal" />Paper account</span><span><i className="legend-line gray" />Starting capital</span><b>₹10,24,860 <em>+2.49%</em></b></div>
        <Sparkline />
        <div className="chart-axis"><span>JAN 06</span><span>JAN 07</span><span>JAN 08</span><span>JAN 09</span><span>JAN 10</span><span>JAN 12</span></div>
      </section>
      <section className="panel market-panel">
        <div className="panel-heading"><div><div className="section-label">MARKET STATUS</div><h2>Markets at a glance</h2></div><button className="text-button" onClick={onExplore}>Explore <span>↗</span></button></div>
        <MarketMini name="NIFTY 50" market="INDIA · NSE" value="23,418.55" change="+0.74%" positive />
        <MarketMini name="S&P 500" market="US · NYSE" value="5,892.16" change="+0.31%" positive />
        <div className="market-foot"><span className="status-dot amber" />Markets shown as synthetic preview values</div>
      </section>
    </div>
    <div className="dashboard-grid lower-grid">
      <section className="panel signals-panel">
        <div className="panel-heading"><div><div className="section-label">LATEST ACTIVITY</div><h2>Strategy signals</h2></div><button className="text-button" onClick={onExplore}>View market <span>↗</span></button></div>
        <div className="table-wrap"><table><thead><tr><th>INSTRUMENT</th><th>STRATEGY</th><th>SIGNAL</th><th>REFERENCE</th><th>TIME</th></tr></thead><tbody>
          <tr><td><b>RELIANCE</b><small>NSE · INDIA</small></td><td>Momentum</td><td><span className="signal buy">BUY</span></td><td>₹1,462.80</td><td>09:45</td></tr>
          <tr><td><b>NVDA</b><small>NASDAQ · US</small></td><td>Breakout</td><td><span className="signal hold">HOLD</span></td><td>$142.36</td><td>09:30</td></tr>
          <tr><td><b>TCS</b><small>NSE · INDIA</small></td><td>Mean Reversion</td><td><span className="signal sell">SELL</span></td><td>₹3,918.25</td><td>09:15</td></tr>
        </tbody></table></div>
      </section>
      <section className="panel risk-panel"><div className="panel-heading"><div><div className="section-label">DETERMINISTIC CONTROLS</div><h2>Risk monitor</h2></div><span className="healthy-tag"><i /> ALL CLEAR</span></div>
        <RiskRow label="Daily loss" value="0.42%" width="22%" />
        <RiskRow label="Portfolio drawdown" value="1.82%" width="23%" />
        <RiskRow label="Largest position" value="14.6%" width="73%" />
        <div className="risk-note"><span>✓</span> New paper orders pass through risk validation.</div>
      </section>
    </div>
  </>;
}

function StatCard({ label, value, delta, positive, detail, icon }: { label: string; value: string; delta: string; positive: boolean; detail: string; icon: string }) {
  return <div className="stat-card"><div className="stat-top"><span>{label}</span><span className="stat-icon">{icon}</span></div><div className="stat-value">{value}</div><div className={`stat-delta ${positive ? "positive" : ""}`}>{delta}</div><div className="stat-detail">{detail}</div></div>;
}

function Sparkline() {
  return <div className="chart-area"><div className="chart-grid"><span>10.3L</span><span>10.2L</span><span>10.1L</span><span>10.0L</span></div><svg viewBox="0 0 800 190" preserveAspectRatio="none" role="img" aria-label="Synthetic demo equity curve"><defs><linearGradient id="fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#4de0c1" stopOpacity=".2"/><stop offset="100%" stopColor="#4de0c1" stopOpacity="0"/></linearGradient></defs><path className="chart-fill" d="M0,155 C45,150 58,132 92,138 S143,158 174,126 S220,113 253,120 S302,90 333,102 S380,111 414,85 S457,98 492,80 S540,96 574,67 S620,76 654,61 S699,72 731,42 S774,54 800,26 V190 H0Z"/><path className="chart-line" d="M0,155 C45,150 58,132 92,138 S143,158 174,126 S220,113 253,120 S302,90 333,102 S380,111 414,85 S457,98 492,80 S540,96 574,67 S620,76 654,61 S699,72 731,42 S774,54 800,26"/><circle cx="800" cy="26" r="5" className="chart-point"/></svg></div>;
}

function MarketMini({ name, market, value, change, positive }: { name: string; market: string; value: string; change: string; positive: boolean }) {
  return <div className="market-mini"><div><strong>{name}</strong><small>{market}</small></div><svg viewBox="0 0 70 24" aria-hidden="true"><path d="M1 19 C12 17 12 8 22 12 S32 17 41 11 S51 13 60 5 S66 8 69 3" fill="none" stroke={positive ? "#4bd7ba" : "#f47683"} strokeWidth="2"/></svg><div className="market-quote"><b>{value}</b><span className={positive ? "up" : "down"}>{change}</span></div></div>;
}

function RiskRow({ label, value, width }: { label: string; value: string; width: string }) {
  return <div className="risk-row"><div><span>{label}</span><b>{value}</b></div><div className="risk-track"><i style={{ width }} /></div></div>;
}

function MarketExplorer({ market, setMarket }: { market: "INDIA" | "US"; setMarket: (value: "INDIA" | "US") => void }) {
  const rows = instrumentRows.filter((row) => row.market === market);
  return <>
    <PageHeading eyebrow="MARKET DATA · HISTORICAL REPLAY" title="Market Explorer" subtitle="Inspect a curated India and US universe with clearly labeled demo data." action={<span className="replay-pill"><span className="pulse-dot" /> SAMPLE REPLAY</span>} />
    <div className="market-controls"><div className="segmented"><button className={market === "INDIA" ? "selected" : ""} onClick={() => setMarket("INDIA")}>🇮🇳 India <small>INR</small></button><button className={market === "US" ? "selected" : ""} onClick={() => setMarket("US")}>🇺🇸 United States <small>USD</small></button></div><select aria-label="Timeframe"><option>15 minute</option><option>Daily</option></select><button className="button-quiet">Jan 06 – Jan 12, 2027⌄</button></div>
    <section className="panel explorer-chart"><div className="panel-heading"><div><div className="section-label">{market === "INDIA" ? "NSE · INDIA · INR" : "NASDAQ · US · USD"}</div><h2>{market === "INDIA" ? "RELIANCE" : "NVDA"} <span className="quote-change">+1.24%</span></h2></div><div className="ohlc"><span>O <b>{market === "INDIA" ? "1,454.10" : "140.82"}</b></span><span>H <b>{market === "INDIA" ? "1,468.90" : "143.12"}</b></span><span>L <b>{market === "INDIA" ? "1,450.20" : "140.54"}</b></span><span>C <b>{market === "INDIA" ? "1,462.80" : "142.36"}</b></span></div></div>
      <div className="candles"><div className="chart-grid candles-grid"><span>1,480</span><span>1,470</span><span>1,460</span><span>1,450</span><span>1,440</span></div>{Array.from({ length: 34 }, (_, i) => { const up = (i * 7 + 3) % 5 > 1; const height = 27 + ((i * 17) % 52); const offset = 16 + ((i * 11) % 38); return <div className={`candle ${up ? "candle-up" : "candle-down"}`} key={i} style={{ height, marginTop: offset }}><i /></div>; })}</div>
      <div className="chart-axis"><span>09:30</span><span>10:15</span><span>11:00</span><span>11:45</span><span>12:30</span><span>13:15</span><span>14:00</span><span>15:15</span></div>
      <div className="indicator-row"><span>INDICATORS</span><b>EMA 20</b><b>RSI 14</b><b>Bollinger Bands</b><button>＋ Add indicator</button></div>
    </section>
    <section className="panel instrument-panel"><div className="panel-heading"><div><div className="section-label">CURATED UNIVERSE</div><h2>{market === "INDIA" ? "Indian equities" : "US equities"}</h2></div><span className="small-muted">{rows.length} demo instruments</span></div><div className="table-wrap"><table><thead><tr><th>SYMBOL</th><th>COMPANY</th><th>MARKET</th><th>LAST PRICE</th><th>CHANGE</th><th>DATA MODE</th></tr></thead><tbody>{rows.map((row) => <tr key={row.symbol}><td><b>{row.symbol}</b></td><td>{row.name}</td><td>{row.market}</td><td>{row.price}</td><td className="up">{row.change}</td><td><span className="data-label">SAMPLE</span></td></tr>)}</tbody></table></div></section>
  </>;
}

function StrategyLab() {
  const strategies = [
    { n: "01", name: "Momentum", key: "MOMENTUM", desc: "Looks for persistent price movement supported by trend and volume confirmation.", indicators: ["EMA crossover", "RSI confirmation", "Volume"], color: "teal" },
    { n: "02", name: "Mean Reversion", key: "MEAN_REVERSION", desc: "Identifies stretched moves that may return toward a recent statistical range.", indicators: ["Bollinger Bands", "RSI", "Z-score"], color: "purple" },
    { n: "03", name: "Breakout", key: "BREAKOUT", desc: "Tracks price moving beyond a recent range with a volume and volatility check.", indicators: ["Range high/low", "ATR", "Volume"], color: "orange" },
  ];
  const [selected, setSelected] = useState("MOMENTUM");
  return <>
    <PageHeading eyebrow="RESEARCH WORKBENCH" title="Strategy Lab" subtitle="Configure baseline rules and review the evidence behind each candidate signal." action={<span className="data-label">BASELINE STRATEGIES</span>} />
    <div className="notice"><span className="notice-icon">i</span><div><strong>Strategy preview</strong><span>Rules are presented for the demo UI. Signal calculation and backtesting are not connected yet.</span></div><span className="notice-tag">RESEARCH ONLY</span></div>
    <div className="strategy-grid">{strategies.map((strategy) => <button className={`strategy-card ${selected === strategy.key ? "strategy-selected" : ""}`} key={strategy.key} onClick={() => setSelected(strategy.key)}><div className="strategy-card-top"><span className={`strategy-number ${strategy.color}`}>{strategy.n}</span><span className="select-radio">{selected === strategy.key ? "●" : "○"}</span></div><div className="strategy-name">{strategy.name}</div><code>{strategy.key}_V1</code><p>{strategy.desc}</p><div className="strategy-indicators">{strategy.indicators.map((indicator) => <span key={indicator}>{indicator}</span>)}</div><div className="strategy-footer"><span><i className="status-dot green" /> READY FOR REPLAY</span><span>→</span></div></button>)}</div>
    <div className="dashboard-grid strategy-bottom"><section className="panel"><div className="panel-heading"><div><div className="section-label">BACKTEST CONFIGURATION</div><h2>Historical replay</h2></div><span className="data-label">SAMPLE SETUP</span></div><div className="form-grid"><label>Market<select><option>India · NSE</option><option>United States · NASDAQ</option></select></label><label>Instrument<select><option>RELIANCE</option><option>TCS</option><option>NVDA</option></select></label><label>Timeframe<select><option>15 minutes</option><option>Daily</option></select></label><label>Starting capital<input value="₹10,00,000" readOnly /></label></div><div className="assumption-line">Costs and slippage will be configurable in the backtest service.</div></section><section className="panel selected-strategy"><div className="section-label">SELECTED STRATEGY</div><h2>{strategies.find((item) => item.key === selected)?.name}</h2><p>Signals will use only candles available at the decision timestamp. Future candles are excluded by design.</p><div className="rule-pill">NO LOOK-AHEAD DATA</div><button className="button-primary" disabled title="Backtest service is not connected yet">Run backtest <span>↗</span></button><small>Backtest engine is coming in the next development step.</small></section></div>
  </>;
}

function PaperTerminal() {
  const [message, setMessage] = useState("");
  return <>
    <PageHeading eyebrow="SIMULATED EXECUTION" title="Paper Terminal" subtitle="Review the paper order workflow and portfolio ledger. No real orders are sent." action={<span className="mode-pill"><i className="status-dot green" /> PAPER MODE</span>} />
    <div className="notice warning-notice"><span className="notice-icon">!</span><div><strong>Paper trading only</strong><span>Order entry is a visual preview and does not create or transmit an order.</span></div><span className="notice-tag">NO BROKER CONNECTION</span></div>
    <div className="paper-grid"><section className="panel order-panel"><div className="panel-heading"><div><div className="section-label">NEW PAPER ORDER</div><h2>Order ticket</h2></div><span className="data-label">PREVIEW</span></div><div className="form-grid"><label>Paper account<select><option>India Demo · INR</option><option>US Demo · USD</option></select></label><label>Instrument<select><option>RELIANCE · NSE</option><option>NVDA · NASDAQ</option></select></label><label>Order side<div className="side-choice"><button className="side-buy">BUY</button><button>SELL</button></div></label><label>Order type<select><option>Market</option><option>Limit (preview)</option></select></label><label>Quantity<input defaultValue="10" inputMode="decimal" /></label><label>Limit price<input placeholder="Optional" /></label></div><div className="order-summary"><span>ESTIMATED VALUE</span><b>₹14,628.00</b><small>Indicative demo only · fees not calculated</small></div><button className="button-primary full-button" onClick={() => setMessage("Demo only: order was not submitted.")}>Review paper order <span>→</span></button>{message && <div className="inline-message">{message}</div>}</section>
      <section className="panel account-panel"><div className="panel-heading"><div><div className="section-label">ACCOUNT SNAPSHOT</div><h2>India Demo</h2></div><span className="currency-chip">INR</span></div><div className="balance-number">₹10,24,860<small>DEMO ACCOUNT EQUITY</small></div><div className="account-stats"><div><span>Available cash</span><b>₹7,83,420</b></div><div><span>Invested value</span><b>₹2,41,440</b></div><div><span>Open positions</span><b>02</b></div><div><span>Unrealised P&amp;L</span><b className="up">+₹24,860</b></div></div><div className="account-foot"><span className="status-dot green" /> Separate paper ledger · INR</div></section></div>
    <section className="panel order-history"><div className="panel-heading"><div><div className="section-label">ORDER LIFECYCLE</div><h2>Recent paper activity</h2></div><span className="small-muted">Sample records</span></div><div className="table-wrap"><table><thead><tr><th>ORDER</th><th>INSTRUMENT</th><th>SIDE</th><th>QTY</th><th>STATUS</th><th>SIMULATED FILL</th></tr></thead><tbody><tr><td>#P-0042</td><td><b>RELIANCE</b><small>NSE · INR</small></td><td><span className="signal buy">BUY</span></td><td>10</td><td><span className="order-status">FILLED</span></td><td>₹1,438.20</td></tr><tr><td>#P-0041</td><td><b>TCS</b><small>NSE · INR</small></td><td><span className="signal sell">SELL</span></td><td>4</td><td><span className="order-status">FILLED</span></td><td>₹3,912.00</td></tr><tr><td>#P-0040</td><td><b>INFY</b><small>NSE · INR</small></td><td><span className="signal buy">BUY</span></td><td>12</td><td><span className="order-status pending">VALIDATING</span></td><td>—</td></tr></tbody></table></div></section>
  </>;
}

function Arena() {
  return <>
    <PageHeading eyebrow="FAIR STRATEGY COMPARISON" title="AI vs AI Arena" subtitle="Compare baseline strategies using the same synthetic replay window and assumptions." action={<button className="button-primary" disabled title="Arena engine is not connected yet">＋ New arena run</button>} />
    <div className="arena-setup"><div><span className="section-label">CURRENT DEMO SCENARIO</span><b>INDIA · RELIANCE · 15 MIN · JAN 06–12</b></div><div><span className="section-label">STARTING CAPITAL</span><b>₹10,00,000</b></div><div><span className="section-label">COSTS &amp; SLIPPAGE</span><b>Same assumptions for all</b></div><span className="data-label">SYNTHETIC REPLAY</span></div>
    <div className="arena-grid"><section className="panel arena-chart-panel"><div className="panel-heading"><div><div className="section-label">PERFORMANCE COMPARISON</div><h2>Strategy equity curves</h2></div><div className="arena-legend"><span><i className="legend-line teal" />Momentum</span><span><i className="legend-line purple" />Mean reversion</span><span><i className="legend-line orange" />Breakout</span></div></div><div className="arena-chart"><div className="chart-grid"><span>10.3L</span><span>10.2L</span><span>10.1L</span><span>10.0L</span></div><svg viewBox="0 0 800 220" preserveAspectRatio="none" aria-label="Synthetic demo arena strategy equity curves"><path d="M0 180 C60 170 85 150 130 165 S190 135 235 142 S295 105 340 125 S400 95 450 105 S520 88 565 92 S630 48 680 70 S740 40 800 35" fill="none" stroke="#4de0c1" strokeWidth="3"/><path d="M0 180 C55 160 100 173 145 152 S210 170 255 140 S315 155 360 130 S420 152 470 117 S530 128 575 110 S630 138 680 102 S740 115 800 88" fill="none" stroke="#a58af4" strokeWidth="2.5"/><path d="M0 180 C60 185 95 145 140 160 S200 130 250 150 S300 100 350 135 S410 82 460 115 S520 90 565 118 S630 63 670 89 S735 45 800 58" fill="none" stroke="#f5a866" strokeWidth="2.5"/></svg></div><div className="chart-axis"><span>JAN 06</span><span>JAN 07</span><span>JAN 08</span><span>JAN 09</span><span>JAN 10</span><span>JAN 12</span></div></section>
      <section className="panel arena-winner"><div className="section-label">DEMO LEADER</div><div className="trophy">✦</div><h2>Momentum</h2><p>Highest sample score under this demo scenario.</p><div className="winner-score"><span>RISK-AWARE SCORE</span><b>0.78</b></div><span className="score-caption">Illustrative only · computed service not connected</span></section></div>
    <section className="panel arena-table"><div className="panel-heading"><div><div className="section-label">LEADERBOARD</div><h2>Same market replay · ranked by risk-aware score</h2></div><span className="small-muted">Illustrative demo values</span></div><div className="table-wrap"><table><thead><tr><th>RANK</th><th>STRATEGY</th><th>TOTAL RETURN</th><th>MAX DRAWDOWN</th><th>WIN RATE</th><th>TRADES</th><th>SCORE</th></tr></thead><tbody><tr><td><span className="rank rank-one">01</span></td><td><b>Momentum</b></td><td className="up">+4.82%</td><td>−1.82%</td><td>61.5%</td><td>13</td><td><b>0.78</b></td></tr><tr><td><span className="rank">02</span></td><td><b>Mean Reversion</b></td><td className="up">+3.26%</td><td>−2.10%</td><td>57.1%</td><td>14</td><td><b>0.69</b></td></tr><tr><td><span className="rank">03</span></td><td><b>Breakout</b></td><td className="down">−0.64%</td><td>−3.48%</td><td>42.9%</td><td>7</td><td><b>0.31</b></td></tr></tbody></table></div><div className="assumption-line">Arena runs are only comparable when instrument, dates, capital, fees, slippage and fill rules match.</div></section>
  </>;
}

export default App;
