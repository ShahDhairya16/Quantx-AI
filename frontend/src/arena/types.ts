import type { UniverseId } from "../strategies/types";

export type Trade = {
  symbol: string; entry_date: string; exit_date: string; entry_price: number; exit_price: number; quantity: number;
  net_pnl: number; return_pct: number; entry_reason: string; exit_reason: string;
};
export type Holding = {
  symbol: string; quantity: number; entry_date: string; entry_price: number; price: number; weight_pct: number;
  return_pct: number; entry_reason: string;
};
export type Metrics = {
  final_equity: number; total_return_pct: number; max_drawdown_pct: number; sharpe_ratio: number | null;
  win_rate_pct: number | null; trade_count: number; volatility_pct: number | null; average_exposure_pct: number;
  fees: number; open_positions: number;
};
export type Score = { return: number; sharpe: number; drawdown: number; total: number };
export type ScoringRule = { name: string; points: number; key: "return" | "sharpe" | "drawdown"; rule: string };
type Weeks = { weeks: number; average_pct: number | null };

export type Contestant = {
  key: string; name: string; is_benchmark: boolean; rank: number | null; metrics: Metrics; score: Score | null;
  weeks: { rising: Weeks; falling: Weeks }; equity: number[]; trades: Trade[]; open_positions: Holding[]; warnings: string[];
  luck: { starts: number; wins: number; low_pct: number; high_pct: number } | null;
};

export type BattleHeader = {
  battle_id: string; status: "RUNNING" | "COMPLETED" | "FAILED"; stage: string | null; processed_steps: number;
  total_steps: number; error: string | null; start_date: string; end_date: string; adjusted_prices: boolean;
  completed_at: string | null; winner?: string | null;
  parameters: { universe: UniverseId; capital: number; max_positions: number; cost_bps_per_side: number; slippage_bps_per_side: number };
};
export type Battle = BattleHeader & {
  dates: string[]; stocks: number; excluded: Array<{ symbol: string; error: string }>; why: string[];
  scoring_rule: ScoringRule[]; contestants: Contestant[]; disclaimer: string;
};

export type Provider = { key: string; name: string; model: string; connected: boolean; free_plan: boolean; key_variable: string };
export type ArenaInfo = {
  strategies: Array<{ key: string; name: string }>; providers: Provider[]; scoring_rule: ScoringRule[];
  adjusted_prices: boolean; disclaimer: string;
};

export type AgentOrder = { symbol: string; action: "BUY" | "SELL"; weight_pct: number | null; reason: string; problem?: string };
export type Decision = {
  market_date: string; status: "OK" | "FAILED"; outlook: string; orders: AgentOrder[]; rejected: AgentOrder[];
  input_tokens: number | null; output_tokens: number | null; latency_ms: number | null; error_detail: string | null;
  decided_at_utc: string;
};
export type Season = {
  universe: UniverseId; capital: number; status: "ACTIVE" | "ENDED"; run_status: "IDLE" | "RUNNING" | "FAILED";
  run_message: string | null; start_date: string | null; last_market_date: string | null; sessions_for_score: number;
  agents: Array<{ key: string; name: string; model: string; decisions: Decision[] }>; dates: string[];
  contestants: Array<{
    key: string; metrics: Metrics; equity: number[]; trades: Trade[]; open_positions: Holding[]; warnings: string[];
    cash_pct: number; score: Score | null;
  }>;
  disclaimer: string;
};
