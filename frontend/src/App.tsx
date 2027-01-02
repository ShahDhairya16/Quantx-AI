import { useEffect, useState } from "react";
import type { FormEvent, ReactNode } from "react";

type Screen = "Overview" | "Market Explorer" | "Strategy Lab" | "Paper Terminal" | "AI vs AI Arena";
type HealthState = "checking" | "online" | "offline";
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ?? "";

type UniverseId = "NIFTY50" | "NIFTY200";
type StrategySignal = {
  symbol: string; company: string; date: string; close: number; rsi: number | null;
  bb_lower: number | null; bb_middle: number | null; bb_upper: number | null;
  signal: "BUY" | "EXIT IF HELD" | "WAIT"; reason: string; adjusted_prices: boolean;
};
type ScanResponse = {
  universe: UniverseId; price_source: string; total_constituents: number; scanned: number;
  failed: number; survivorship_warning: string; results: StrategySignal[];
};
type BacktestResponse = {
  universe: UniverseId; symbol: string; company: string; price_source: string;
  survivorship_warning: string;
  summary: {
    initial_capital: number; final_equity: number; net_pnl: number;
    total_return_pct: number; max_drawdown_pct: number; trade_count: number;
    win_rate_pct: number; profit_factor: number | null;
  };
  trades: Array<{
    entry_date: string; exit_date: string; entry_price: number; exit_price: number;
    quantity: number; net_pnl: number; return_pct: number; exit_reason: string;
  }>;
};

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const token = localStorage.getItem("quantx_access_token");
  const response = await fetch(API_BASE_URL + path, {
    ...init,
    headers: {
      ...(init?.headers ?? {}),
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
    },
  });
  const payload = await response.json().catch(() => ({}));
  if (response.status === 401) {
    localStorage.removeItem("quantx_access_token");
    window.dispatchEvent(new Event("quantx-auth-expired"));
  }
  if (!response.ok) {
    const detail = typeof payload === "object" && payload !== null && "detail" in payload
      ? String((payload as { detail: unknown }).detail)
      : "Request failed (" + response.status + ")";
    throw new Error(detail);
  }
  return payload as T;
}

function postJson<T>(path: string, body: unknown): Promise<T> {
  return requestJson<T>(path, { method: "POST", body: JSON.stringify(body) });
}

function getJson<T>(path: string): Promise<T> {
  return requestJson<T>(path);
}

type StockMember = { symbol: string; company: string };
type StockPrice = {
  symbol: string; company?: string; date: string; open: number; high: number;
  low: number; close: number; raw_close: number; adjusted_close: number | null;
  adjusted: boolean; volume: number; source: string;
};
type UniversePrices = {
  universe: UniverseId; date: string; count: number; expected_count: number;
  missing_symbols: string[]; prices: StockPrice[];
};

function dateDaysAgo(days: number): string {
  const value = new Date();
  value.setDate(value.getDate() - days);
  return value.toISOString().slice(0, 10);
}

function formatINR(value: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(value);
}

const navigation: { label: Screen; short: string }[] = [
  { label: "Overview", short: "01" },
  { label: "Market Explorer", short: "02" },
  { label: "Strategy Lab", short: "03" },
  { label: "Paper Terminal", short: "04" },
  { label: "AI vs AI Arena", short: "05" },
];

function LoginScreen({ onAuthenticated }: { onAuthenticated: (token: string) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submitLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await requestJson<{ access_token: string }>("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      localStorage.setItem("quantx_access_token", result.access_token);
      onAuthenticated(result.access_token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Login failed.");
    } finally {
      setBusy(false);
    }
  }

  return <main className="login-shell">
    <section className="login-card">
      <a className="brand login-brand" href="#login"><span className="brand-mark">Q</span><span><strong>QUANTX</strong><small>AI TRADING LAB</small></span></a>
      <div className="section-label">SECURE PROJECT WORKSPACE</div>
      <h1>Sign in</h1>
      <p>Use the demo credentials configured by your project administrator.</p>
      <form onSubmit={submitLogin} className="login-form">
        <label>Email<input type="email" autoComplete="username" value={email} onChange={(event) => setEmail(event.target.value)} required /></label>
        <label>Password<input type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required /></label>
        {error && <div className="login-error">{error}</div>}
        <button className="button-primary full-button" type="submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"} <span>→</span></button>
      </form>
      <small className="login-footnote">Research simulator · no real orders</small>
    </section>
  </main>;
}
function App() {
  const [accessToken, setAccessToken] = useState(() => localStorage.getItem("quantx_access_token") ?? "");
  const [screen, setScreen] = useState<Screen>("Overview");
  const [health, setHealth] = useState<HealthState>("checking");
  const [pythonHealth, setPythonHealth] = useState<HealthState>("checking");
  const [market, setMarket] = useState<"INDIA" | "US">("INDIA");

  useEffect(() => {
    const expireSession = () => setAccessToken("");
    window.addEventListener("quantx-auth-expired", expireSession);
    return () => window.removeEventListener("quantx-auth-expired", expireSession);
  }, []);

  useEffect(() => {
    let active = true;
    fetch(API_BASE_URL + "/api/v1/health")
      .then((response) => {
        if (!response.ok) throw new Error("Backend unavailable");
        return response.json();
      })
      .then((data: { status?: string }) => {
        if (active) setHealth(data.status === "UP" ? "online" : "offline");
      })
      .catch(() => active && setHealth("offline"));
    fetch(API_BASE_URL + "/api/v1/engine/health")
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

  if (!accessToken) return <LoginScreen onAuthenticated={setAccessToken} />;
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
          <div className="user-chip"><div className="avatar">Q</div><div><strong>Project user</strong><small>Authenticated</small></div><button className="logout-button" onClick={() => { localStorage.removeItem("quantx_access_token"); setAccessToken(""); }}>Sign out</button></div>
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
  const [universe, setUniverse] = useState<UniverseId>("NIFTY50");
  const [tradingDate, setTradingDate] = useState(dateDaysAgo(1));
  const [symbol, setSymbol] = useState("RELIANCE");
  const [stocks, setStocks] = useState<StockMember[]>([]);
  const [prices, setPrices] = useState<UniversePrices | null>(null);
  const [singlePrice, setSinglePrice] = useState<(StockPrice & { note?: string; latest_available?: boolean }) | null>(null);
  const [loading, setLoading] = useState("");
  const [error, setError] = useState("");

  async function loadStocks() {
    setLoading("stocks");
    setError("");
    try {
      const result = await getJson<{ stocks: StockMember[] }>("/api/v1/market/universes/" + universe + "/stocks");
      setStocks(result.stocks);
      setPrices(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load the constituent list.");
    } finally {
      setLoading("");
    }
  }

  async function loadPrices() {
    setLoading("prices");
    setError("");
    try {
      const result = await getJson<UniversePrices>(
        "/api/v1/market/universes/" + universe + "/prices?date=" + encodeURIComponent(tradingDate),
      );
      setPrices(result);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load the daily snapshot.");
    } finally {
      setLoading("");
    }
  }

  async function loadSymbolPrice(latest: boolean) {
    setLoading("symbol");
    setError("");
    setSinglePrice(null);
    try {
      const path = latest
        ? "/api/v1/market/stocks/" + encodeURIComponent(symbol.trim().toUpperCase()) + "/latest"
        : "/api/v1/market/stocks/" + encodeURIComponent(symbol.trim().toUpperCase()) + "/price?date=" + encodeURIComponent(tradingDate);
      const result = await getJson<StockPrice & { note?: string; latest_available?: boolean }>(path);
      setSinglePrice(result);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load this stock price.");
    } finally {
      setLoading("");
    }
  }

  if (market === "US") {
    return <>
      <PageHeading eyebrow="MARKET DATA · US" title="US market" subtitle="The first connected market-data workflow is India EOD through TejHQ. US data is not connected yet." action={<span className="data-label">NOT CONNECTED</span>} />
      <div className="market-controls"><div className="segmented"><button onClick={() => setMarket("INDIA")}>🇮🇳 India <small>INR</small></button><button className="selected">🇺🇸 United States <small>USD</small></button></div></div>
      <section className="panel"><div className="section-label">DATA PROVIDER</div><h2>US provider is a separate integration</h2><p className="small-muted">The India API uses NSE daily closes and does not return US exchange prices.</p></section>
    </>;
  }

  return <>
    <PageHeading eyebrow="NSE · DAILY END-OF-DAY DATA" title="India Market Explorer" subtitle="Current NIFTY constituents and TejHQ daily closing prices." action={<span className="replay-pill"><span className="pulse-dot" /> EOD DATA</span>} />
    <div className="market-controls"><div className="segmented"><button className="selected">🇮🇳 India <small>INR</small></button><button onClick={() => setMarket("US")}>🇺🇸 United States <small>USD</small></button></div>
      <select aria-label="NIFTY universe" value={universe} onChange={(event) => { setUniverse(event.target.value as UniverseId); setStocks([]); setPrices(null); }}><option value="NIFTY50">NIFTY 50</option><option value="NIFTY200">NIFTY 200</option></select>
      <input aria-label="Trading date" type="date" value={tradingDate} onChange={(event) => setTradingDate(event.target.value)} />
      <button className="button-quiet" onClick={loadStocks} disabled={loading !== ""}>{loading === "stocks" ? "Loading…" : "Load constituents"}</button>
      <button className="button-primary" onClick={loadPrices} disabled={loading !== ""}>{loading === "prices" ? "Fetching closes…" : "Fetch all closes"} <span>↗</span></button>
    </div>
    <section className="panel market-single-panel">
      <div className="panel-heading"><div><div className="section-label">ONE STOCK · DAILY CLOSE</div><h2>Latest or selected-date price</h2></div><span className="data-label">TEJHQ</span></div>
      <div className="market-single-controls">
        <label>Symbol<input value={symbol} onChange={(event) => setSymbol(event.target.value.toUpperCase())} placeholder="RELIANCE" /></label>
        <button className="button-quiet" onClick={() => loadSymbolPrice(true)} disabled={loading !== "" || !symbol.trim()}>{loading === "symbol" ? "Fetching…" : "Latest available close"}</button>
        <button className="button-quiet" onClick={() => loadSymbolPrice(false)} disabled={loading !== "" || !symbol.trim()}>Close on selected date</button>
      </div>
      {singlePrice && <div className="price-result"><div><span>{singlePrice.symbol} · {singlePrice.date}</span><strong>{formatINR(singlePrice.close)}</strong><small>{singlePrice.adjusted ? "Corporate-action adjusted close" : "Raw close"} · volume {singlePrice.volume.toLocaleString("en-IN")}</small></div><span className="data-label">{singlePrice.source}</span></div>}
      <div className="assumption-line">Latest means the newest EOD bar currently available; it may be the previous trading session until TejHQ publishes today’s bhavcopy.</div>
    </section>
    {error && <div className="notice warning-notice"><span className="notice-icon">!</span><div><strong>Market request failed</strong><span>{error}</span></div></div>}
    {prices && <section className="panel instrument-panel market-data-panel"><div className="panel-heading"><div><div className="section-label">ONE TRADING DATE</div><h2>{prices.universe} · {prices.date}</h2></div><span className="small-muted">{prices.count}/{prices.expected_count} prices</span></div><div className="table-wrap"><table><thead><tr><th>SYMBOL</th><th>COMPANY</th><th>DATE</th><th>OPEN</th><th>HIGH</th><th>LOW</th><th>CLOSE</th><th>VOLUME</th></tr></thead><tbody>{prices.prices.map((row) => <tr key={row.symbol} onClick={() => setSymbol(row.symbol)} className="strategy-signal-row"><td><b>{row.symbol}</b></td><td>{row.company}</td><td>{row.date}</td><td>{formatINR(row.open)}</td><td>{formatINR(row.high)}</td><td>{formatINR(row.low)}</td><td>{formatINR(row.close)}</td><td>{row.volume.toLocaleString("en-IN")}</td></tr>)}</tbody></table></div>{prices.missing_symbols.length > 0 && <div className="assumption-line">No snapshot row for: {prices.missing_symbols.join(", ")}</div>}</section>}
    {!prices && stocks.length > 0 && <section className="panel instrument-panel market-data-panel"><div className="panel-heading"><div><div className="section-label">CURRENT CONSTITUENTS</div><h2>{universe}</h2></div><span className="small-muted">{stocks.length} stocks</span></div><div className="table-wrap"><table><thead><tr><th>SYMBOL</th><th>COMPANY</th></tr></thead><tbody>{stocks.map((row) => <tr key={row.symbol} onClick={() => setSymbol(row.symbol)} className="strategy-signal-row"><td><b>{row.symbol}</b></td><td>{row.company}</td></tr>)}</tbody></table></div><div className="assumption-line">This is today’s constituent list, not a historical point-in-time membership list.</div></section>}
  </>;
}
function StrategyLab() {
  const [universe, setUniverse] = useState<UniverseId>("NIFTY50");
  const [startDate, setStartDate] = useState(dateDaysAgo(365));
  const [endDate, setEndDate] = useState(dateDaysAgo(0));
  const [symbol, setSymbol] = useState("RELIANCE");
  const [capital, setCapital] = useState("1000000");
  const [oversold, setOversold] = useState("30");
  const [exitRsi, setExitRsi] = useState("50");
  const [stopLoss, setStopLoss] = useState("5");
  const [scan, setScan] = useState<ScanResponse | null>(null);
  const [backtest, setBacktest] = useState<BacktestResponse | null>(null);
  const [loading, setLoading] = useState<"scan" | "backtest" | null>(null);
  const [error, setError] = useState("");

  const settings = {
    rsi_period: 14,
    rsi_oversold: Number(oversold),
    rsi_exit: Number(exitRsi),
    bb_period: 20,
    bb_std: 2,
    stop_loss_pct: Number(stopLoss),
    cost_bps_per_side: 15,
    slippage_bps_per_side: 5,
  };

  async function runScan() {
    setLoading("scan");
    setError("");
    setBacktest(null);
    try {
      const result = await postJson<ScanResponse>("/api/v1/strategy/rsi-bollinger/scan", {
        universe,
        start_date: dateDaysAgo(180),
        end_date: endDate,
        settings,
      });
      setScan(result);
      if (result.results.length > 0 && !result.results.some((row) => row.symbol === symbol)) {
        setSymbol(result.results[0].symbol);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Signal scan failed.");
    } finally {
      setLoading(null);
    }
  }

  async function runBacktest() {
    setLoading("backtest");
    setError("");
    try {
      const result = await postJson<BacktestResponse>("/api/v1/strategy/rsi-bollinger/backtest", {
        universe,
        symbol: symbol.trim().toUpperCase(),
        start_date: startDate,
        end_date: endDate,
        initial_capital: Number(capital),
        settings,
      });
      setBacktest(result);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Backtest failed.");
    } finally {
      setLoading(null);
    }
  }

  return <>
    <PageHeading eyebrow="INDIA · DAILY EOD RESEARCH" title="RSI + Bollinger Re-entry" subtitle="A deterministic, long-only research strategy for current NIFTY 50 and NIFTY 200 constituents." action={<span className="data-label">STRATEGY V1</span>} />
    <div className="notice"><span className="notice-icon">i</span><div><strong>How this first version works</strong><span>Arm when RSI is oversold and price closes below the lower band; enter only after price recovers above the band with RSI turning up. Exit at the middle band, the RSI exit level, or the stop.</span></div><span className="notice-tag">DAILY · PAPER RESEARCH</span></div>
    <div className="dashboard-grid strategy-workbench">
      <section className="panel">
        <div className="panel-heading"><div><div className="section-label">UNIVERSE SCAN</div><h2>Find confirmed entry conditions</h2></div><span className="data-label">NSE</span></div>
        <div className="form-grid strategy-form">
          <label>Index universe<select value={universe} onChange={(event) => { setUniverse(event.target.value as UniverseId); setScan(null); setBacktest(null); }}><option value="NIFTY50">NIFTY 50 · 50 stocks</option><option value="NIFTY200">NIFTY 200 · 200 stocks</option></select></label>
          <label>RSI oversold<input type="number" min="5" max="45" value={oversold} onChange={(event) => setOversold(event.target.value)} /></label>
          <label>RSI exit level<input type="number" min="40" max="90" value={exitRsi} onChange={(event) => setExitRsi(event.target.value)} /></label>
          <label>Stop loss (%)<input type="number" min="0.1" max="25" step="0.1" value={stopLoss} onChange={(event) => setStopLoss(event.target.value)} /></label>
        </div>
        <div className="assumption-line">Uses adjusted daily OHLCV when TEJHQ_API_KEY is configured. A cold NIFTY 200 scan may use up to 200 TejHQ requests; repeat scans are cached by the backend.</div>
        <button className="button-primary" onClick={runScan} disabled={loading !== null}>{loading === "scan" ? "Scanning constituents…" : "Scan latest signals"} <span>↗</span></button>
      </section>
      <section className="panel">
        <div className="panel-heading"><div><div className="section-label">SINGLE-STOCK BACKTEST</div><h2>Review one constituent</h2></div><span className="data-label">NEXT-OPEN FILLS</span></div>
        <div className="form-grid strategy-form">
          <label>Symbol<input value={symbol} onChange={(event) => setSymbol(event.target.value.toUpperCase())} placeholder="RELIANCE" /></label>
          <label>Starting capital (₹)<input type="number" min="1000" value={capital} onChange={(event) => setCapital(event.target.value)} /></label>
          <label>From<input type="date" value={startDate} max={endDate} onChange={(event) => setStartDate(event.target.value)} /></label>
          <label>To<input type="date" value={endDate} min={startDate} onChange={(event) => setEndDate(event.target.value)} /></label>
        </div>
        <div className="assumption-line">Backtest costs: 15 bps per side plus 5 bps slippage per side. Both are estimates and configurable in the API.</div>
        <button className="button-quiet" onClick={runBacktest} disabled={loading !== null || !symbol.trim()}>{loading === "backtest" ? "Running backtest…" : "Run selected-symbol backtest"} <span>↗</span></button>
      </section>
    </div>
    {error && <div className="notice warning-notice"><span className="notice-icon">!</span><div><strong>Request could not complete</strong><span>{error}</span></div></div>}
    {scan && <>
      <section className="panel strategy-results">
        <div className="panel-heading"><div><div className="section-label">LATEST TECHNICAL CONDITIONS</div><h2>{scan.universe === "NIFTY50" ? "NIFTY 50" : "NIFTY 200"} constituent scan</h2></div><span className="small-muted">{scan.scanned}/{scan.total_constituents} scanned · {scan.price_source}</span></div>
        <div className="notice warning-notice compact-notice"><span className="notice-icon">!</span><div><strong>Current members only</strong><span>{scan.survivorship_warning}</span></div></div>
        {scan.failed > 0 && <div className="assumption-line">{scan.failed} symbols could not be read. Check provider limits or the failed-symbol details in the API response.</div>}
        <div className="table-wrap"><table><thead><tr><th>SYMBOL</th><th>COMPANY</th><th>DATE</th><th>ADJ. CLOSE</th><th>RSI</th><th>LOWER BB</th><th>STATUS</th><th>REASON</th></tr></thead><tbody>{scan.results.map((row) => <tr key={row.symbol} onClick={() => setSymbol(row.symbol)} className="strategy-signal-row"><td><b>{row.symbol}</b></td><td>{row.company}</td><td>{row.date}</td><td>{formatINR(row.close)}</td><td>{row.rsi === null ? "—" : row.rsi.toFixed(1)}</td><td>{row.bb_lower === null ? "—" : formatINR(row.bb_lower)}</td><td><span className={"signal " + (row.signal === "BUY" ? "buy" : row.signal === "EXIT IF HELD" ? "sell" : "hold")}>{row.signal === "EXIT IF HELD" ? "EXIT (IF HELD)" : row.signal}</span></td><td>{row.reason}</td></tr>)}</tbody></table></div>
      </section>
    </>}
    {backtest && <section className="panel strategy-results">
      <div className="panel-heading"><div><div className="section-label">HISTORICAL REPLAY · {backtest.symbol}</div><h2>{backtest.company}</h2></div><span className="small-muted">{backtest.price_source}</span></div>
      <div className="stat-grid strategy-stat-grid">
        <StatCard label="NET RETURN" value={backtest.summary.total_return_pct.toFixed(2) + "%"} delta={formatINR(backtest.summary.net_pnl)} positive={backtest.summary.net_pnl >= 0} detail={"Final equity " + formatINR(backtest.summary.final_equity)} icon="↗" />
        <StatCard label="MAX DRAWDOWN" value={backtest.summary.max_drawdown_pct.toFixed(2) + "%"} delta="Peak-to-trough" positive={false} detail="Computed on daily marked equity" icon="↘" />
        <StatCard label="WIN RATE" value={backtest.summary.win_rate_pct.toFixed(1) + "%"} delta={backtest.summary.trade_count + " closed trades"} positive={backtest.summary.win_rate_pct >= 50} detail={"Profit factor " + (backtest.summary.profit_factor === null ? "—" : backtest.summary.profit_factor.toFixed(2))} icon="◎" />
        <StatCard label="INITIAL CAPITAL" value={formatINR(backtest.summary.initial_capital)} delta="Long only" positive={true} detail="Single-symbol simulation" icon="₹" />
      </div>
      <div className="assumption-line">{backtest.survivorship_warning} Entry and exit decisions use completed daily bars; orders are simulated at the next session open, except stop-loss fills.</div>
      <div className="table-wrap"><table><thead><tr><th>ENTRY</th><th>EXIT</th><th>BUY PRICE</th><th>SELL PRICE</th><th>QTY</th><th>NET P&amp;L</th><th>RETURN</th><th>EXIT REASON</th></tr></thead><tbody>{backtest.trades.map((trade, index) => <tr key={trade.entry_date + "-" + index}><td>{trade.entry_date}</td><td>{trade.exit_date}</td><td>{formatINR(trade.entry_price)}</td><td>{formatINR(trade.exit_price)}</td><td>{trade.quantity}</td><td className={trade.net_pnl >= 0 ? "up" : "down"}>{formatINR(trade.net_pnl)}</td><td>{trade.return_pct.toFixed(2)}%</td><td>{trade.exit_reason}</td></tr>)}{backtest.trades.length === 0 && <tr><td colSpan={8}>No completed entries in this date range under the selected rules.</td></tr>}</tbody></table></div>
    </section>}
    <div className="assumption-line strategy-footnote">This is an educational, end-of-day strategy simulator. It does not place orders. Indicator math is deterministic; AI is not used to invent or alter signals. Use paper results and out-of-sample evaluation before drawing conclusions.</div>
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
