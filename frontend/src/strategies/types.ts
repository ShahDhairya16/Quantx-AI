export type UniverseId = "NIFTY50" | "NIFTY200";
export type Direction = "BULLISH" | "BEARISH" | "NEUTRAL";
export type ParameterValue = number | string | boolean;
export type Parameters = Record<string, ParameterValue>;
export type Kind = "price" | "percent" | "number" | "integer" | "text" | "flag";
export type MetricValue = number | string | null;

export type Column = { key: string; label: string; kind: Kind; in_table: boolean };

export type Execution = {
  execution_id: string; status: "RUNNING" | "COMPLETED" | "FAILED"; universe: UniverseId;
  universe_source: string | null; market_data_date: string | null; adjusted_prices: boolean;
  parameters: Parameters; total_stocks: number; processed_stocks: number; successful_stocks: number;
  failed_stocks: number; bullish: number; bearish: number; neutral: number; error: string | null;
  failures: Array<{ symbol: string; error: string }>; calculated_at: string | null;
};

export type Market = { status: "OPEN" | "CLOSED"; prices: string; adjusted_prices: boolean };

export type StrategyCard = { key: string; name: string; description: string; latest: Execution | null };
export type StrategyList = { market: Market; disclaimer: string; strategies: StrategyCard[] };

export type RankingRow = {
  rank: number; symbol: string; company: string; price: number; date: string; score: number;
  signal: Direction; signal_label: string; metrics: Record<string, MetricValue>; warnings: string[];
};

export type FieldSchema = {
  title?: string; type?: string; enum?: string[]; minimum?: number; maximum?: number;
};

export type Configuration = {
  parameters: Parameters; defaults: Parameters; customised: boolean; schema: Record<string, FieldSchema>;
};

export type StrategyOverview = {
  key: string; name: string; description: string; methodology: string[]; score_label: string;
  market: Market; disclaimer: string; columns: Column[]; configuration: Configuration; latest: Execution | null;
  metrics: { strongest: RankingRow | null; averages: Array<{ label: string; kind: Kind; value: number }> } | null;
};

export type Rankings = {
  columns: Column[]; score_label: string; page: number; pages: number; total: number; results: RankingRow[];
};

export type SeriesPoint = { date: string; close: number } & Record<string, MetricValue>;
export type Panel = {
  title: string; lines: string[]; bars: string[]; zero: boolean; guides: Array<{ label: string; value: number }>;
};

export type StockDetail = {
  symbol: string; company: string; score_label: string; columns: Column[]; price_overlays: string[]; panels: Panel[];
  adjusted_prices: boolean; market_data_date: string; rank: number | null; warnings: string[];
  latest: Record<string, MetricValue> & { close: number; score: number | null; signal: Direction; signal_label: string };
  signal_history: Array<{ date: string; close: number; signal: Direction; signal_label: string }>;
  series: SeriesPoint[];
};

export type Backtest = {
  symbol: string; start_date: string; end_date: string; disclaimer: string; warnings: string[];
  summary: {
    final_equity: number; net_pnl: number; total_return_pct: number; cagr_pct: number | null; max_drawdown_pct: number;
    sharpe_ratio: number | null; win_rate_pct: number | null; trade_count: number;
    average_profit_per_trade: number | null; profit_factor: number | null;
  };
  trades: Array<{
    entry_date: string; exit_date: string; entry_price: number; exit_price: number; quantity: number;
    net_pnl: number; return_pct: number; exit_reason: string;
  }>;
  equity_curve: Array<{ date: string; equity: number }>;
};
