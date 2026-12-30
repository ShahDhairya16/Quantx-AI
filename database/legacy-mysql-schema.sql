-- QUANTX AI MVP schema for XAMPP MySQL / MariaDB
-- Import with phpMyAdmin or: mysql -u root -p < quantx_mysql_schema.sql
-- No real-money trading. This schema stores research and paper-trading data only.

CREATE DATABASE IF NOT EXISTS quantx_ai
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
USE quantx_ai;

CREATE TABLE IF NOT EXISTS app_users (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  email VARCHAR(255) NOT NULL,
  password_hash VARCHAR(255) NULL,
  display_name VARCHAR(120) NOT NULL,
  role VARCHAR(24) NOT NULL DEFAULT 'USER',
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (id),
  UNIQUE KEY uq_app_users_email (email)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS instruments (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  market VARCHAR(12) NOT NULL,
  exchange_code VARCHAR(16) NOT NULL,
  symbol VARCHAR(40) NOT NULL,
  name VARCHAR(160) NOT NULL,
  currency CHAR(3) NOT NULL,
  sector VARCHAR(100) NULL,
  tick_size DECIMAL(18,6) NULL,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (id),
  UNIQUE KEY uq_instrument_exchange_symbol (exchange_code, symbol),
  KEY ix_instruments_market_active (market, is_active),
  KEY ix_instruments_sector (sector)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS market_candles (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  instrument_id BIGINT UNSIGNED NOT NULL,
  interval_code VARCHAR(12) NOT NULL,
  timestamp_utc DATETIME(3) NOT NULL,
  open_price DECIMAL(20,8) NOT NULL,
  high_price DECIMAL(20,8) NOT NULL,
  low_price DECIMAL(20,8) NOT NULL,
  close_price DECIMAL(20,8) NOT NULL,
  volume DECIMAL(24,6) NULL,
  source VARCHAR(80) NOT NULL,
  data_mode VARCHAR(20) NOT NULL DEFAULT 'HISTORICAL',
  adjustment_version VARCHAR(40) NULL,
  ingested_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (id),
  UNIQUE KEY uq_candle_instrument_interval_time (instrument_id, interval_code, timestamp_utc),
  KEY ix_candles_time (timestamp_utc),
  CONSTRAINT fk_candles_instrument FOREIGN KEY (instrument_id) REFERENCES instruments (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS trading_strategies (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  strategy_key VARCHAR(40) NOT NULL,
  display_name VARCHAR(100) NOT NULL,
  version VARCHAR(32) NOT NULL,
  description VARCHAR(1000) NULL,
  default_parameters JSON NULL,
  is_enabled TINYINT(1) NOT NULL DEFAULT 1,
  created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (id),
  UNIQUE KEY uq_strategy_key_version (strategy_key, version)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS trading_signals (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  instrument_id BIGINT UNSIGNED NOT NULL,
  strategy_id BIGINT UNSIGNED NOT NULL,
  side VARCHAR(8) NOT NULL,
  timeframe VARCHAR(12) NOT NULL,
  generated_at_utc DATETIME(3) NOT NULL,
  data_timestamp_utc DATETIME(3) NOT NULL,
  reference_price DECIMAL(20,8) NOT NULL,
  score DECIMAL(8,6) NULL,
  stop_price DECIMAL(20,8) NULL,
  target_price DECIMAL(20,8) NULL,
  rationale_codes JSON NULL,
  explanation TEXT NULL,
  expires_at_utc DATETIME(3) NULL,
  created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (id),
  KEY ix_signals_instrument_time (instrument_id, generated_at_utc),
  KEY ix_signals_strategy_time (strategy_id, generated_at_utc),
  CONSTRAINT fk_signals_instrument FOREIGN KEY (instrument_id) REFERENCES instruments (id),
  CONSTRAINT fk_signals_strategy FOREIGN KEY (strategy_id) REFERENCES trading_strategies (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS paper_accounts (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL,
  account_name VARCHAR(100) NOT NULL,
  currency CHAR(3) NOT NULL,
  starting_cash DECIMAL(20,4) NOT NULL,
  current_cash DECIMAL(20,4) NOT NULL,
  account_mode VARCHAR(20) NOT NULL DEFAULT 'PAPER_MANUAL',
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (id),
  KEY ix_accounts_user_active (user_id, is_active),
  CONSTRAINT fk_accounts_user FOREIGN KEY (user_id) REFERENCES app_users (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS paper_orders (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  account_id BIGINT UNSIGNED NOT NULL,
  instrument_id BIGINT UNSIGNED NOT NULL,
  signal_id BIGINT UNSIGNED NULL,
  idempotency_key VARCHAR(100) NOT NULL,
  side VARCHAR(8) NOT NULL,
  order_type VARCHAR(12) NOT NULL DEFAULT 'MARKET',
  quantity DECIMAL(20,8) NOT NULL,
  limit_price DECIMAL(20,8) NULL,
  status VARCHAR(20) NOT NULL DEFAULT 'CREATED',
  requested_at_utc DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  updated_at_utc DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  rejection_code VARCHAR(64) NULL,
  rejection_detail VARCHAR(500) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_paper_order_idempotency (idempotency_key),
  KEY ix_orders_account_time (account_id, requested_at_utc),
  KEY ix_orders_status_time (status, requested_at_utc),
  CONSTRAINT fk_orders_account FOREIGN KEY (account_id) REFERENCES paper_accounts (id),
  CONSTRAINT fk_orders_instrument FOREIGN KEY (instrument_id) REFERENCES instruments (id),
  CONSTRAINT fk_orders_signal FOREIGN KEY (signal_id) REFERENCES trading_signals (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS paper_fills (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  order_id BIGINT UNSIGNED NOT NULL,
  fill_quantity DECIMAL(20,8) NOT NULL,
  fill_price DECIMAL(20,8) NOT NULL,
  fees DECIMAL(20,4) NOT NULL DEFAULT 0,
  slippage DECIMAL(20,4) NOT NULL DEFAULT 0,
  filled_at_utc DATETIME(3) NOT NULL,
  fill_reference VARCHAR(100) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_fill_reference (fill_reference),
  KEY ix_fills_order_time (order_id, filled_at_utc),
  CONSTRAINT fk_fills_order FOREIGN KEY (order_id) REFERENCES paper_orders (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS portfolio_positions (
  account_id BIGINT UNSIGNED NOT NULL,
  instrument_id BIGINT UNSIGNED NOT NULL,
  quantity DECIMAL(20,8) NOT NULL DEFAULT 0,
  average_cost DECIMAL(20,8) NOT NULL DEFAULT 0,
  realised_pnl DECIMAL(20,4) NOT NULL DEFAULT 0,
  updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (account_id, instrument_id),
  CONSTRAINT fk_positions_account FOREIGN KEY (account_id) REFERENCES paper_accounts (id),
  CONSTRAINT fk_positions_instrument FOREIGN KEY (instrument_id) REFERENCES instruments (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS cash_ledger (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  account_id BIGINT UNSIGNED NOT NULL,
  order_id BIGINT UNSIGNED NULL,
  fill_id BIGINT UNSIGNED NULL,
  entry_type VARCHAR(24) NOT NULL,
  amount DECIMAL(20,4) NOT NULL,
  currency CHAR(3) NOT NULL,
  balance_after DECIMAL(20,4) NOT NULL,
  note VARCHAR(300) NULL,
  created_at_utc DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (id),
  UNIQUE KEY uq_ledger_fill_type (fill_id, entry_type),
  KEY ix_ledger_account_time (account_id, created_at_utc),
  CONSTRAINT fk_ledger_account FOREIGN KEY (account_id) REFERENCES paper_accounts (id),
  CONSTRAINT fk_ledger_order FOREIGN KEY (order_id) REFERENCES paper_orders (id),
  CONSTRAINT fk_ledger_fill FOREIGN KEY (fill_id) REFERENCES paper_fills (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS risk_events (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  account_id BIGINT UNSIGNED NOT NULL,
  order_id BIGINT UNSIGNED NULL,
  decision VARCHAR(12) NOT NULL,
  reason_code VARCHAR(64) NOT NULL,
  details JSON NULL,
  checked_at_utc DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (id),
  KEY ix_risk_account_time (account_id, checked_at_utc),
  KEY ix_risk_order (order_id),
  CONSTRAINT fk_risk_account FOREIGN KEY (account_id) REFERENCES paper_accounts (id),
  CONSTRAINT fk_risk_order FOREIGN KEY (order_id) REFERENCES paper_orders (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS backtest_runs (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL,
  strategy_id BIGINT UNSIGNED NOT NULL,
  instrument_id BIGINT UNSIGNED NOT NULL,
  interval_code VARCHAR(12) NOT NULL,
  start_date DATE NOT NULL,
  end_date DATE NOT NULL,
  starting_capital DECIMAL(20,4) NOT NULL,
  fee_rate DECIMAL(12,8) NOT NULL DEFAULT 0,
  slippage_rate DECIMAL(12,8) NOT NULL DEFAULT 0,
  parameters JSON NULL,
  metrics JSON NULL,
  status VARCHAR(20) NOT NULL DEFAULT 'QUEUED',
  error_detail VARCHAR(1000) NULL,
  created_at_utc DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  completed_at_utc DATETIME(3) NULL,
  PRIMARY KEY (id),
  KEY ix_backtests_user_time (user_id, created_at_utc),
  KEY ix_backtests_instrument_range (instrument_id, start_date, end_date),
  CONSTRAINT fk_backtest_user FOREIGN KEY (user_id) REFERENCES app_users (id),
  CONSTRAINT fk_backtest_strategy FOREIGN KEY (strategy_id) REFERENCES trading_strategies (id),
  CONSTRAINT fk_backtest_instrument FOREIGN KEY (instrument_id) REFERENCES instruments (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS arena_runs (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL,
  market VARCHAR(12) NOT NULL,
  instrument_id BIGINT UNSIGNED NOT NULL,
  interval_code VARCHAR(12) NOT NULL,
  start_date DATE NOT NULL,
  end_date DATE NOT NULL,
  starting_capital DECIMAL(20,4) NOT NULL,
  fee_rate DECIMAL(12,8) NOT NULL DEFAULT 0,
  slippage_rate DECIMAL(12,8) NOT NULL DEFAULT 0,
  scoring_rule VARCHAR(200) NOT NULL,
  status VARCHAR(20) NOT NULL DEFAULT 'QUEUED',
  created_at_utc DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  completed_at_utc DATETIME(3) NULL,
  PRIMARY KEY (id),
  KEY ix_arena_user_time (user_id, created_at_utc),
  CONSTRAINT fk_arena_user FOREIGN KEY (user_id) REFERENCES app_users (id),
  CONSTRAINT fk_arena_instrument FOREIGN KEY (instrument_id) REFERENCES instruments (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS arena_results (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  arena_run_id BIGINT UNSIGNED NOT NULL,
  strategy_id BIGINT UNSIGNED NOT NULL,
  total_return DECIMAL(14,8) NULL,
  max_drawdown DECIMAL(14,8) NULL,
  win_rate DECIMAL(14,8) NULL,
  trade_count INT UNSIGNED NOT NULL DEFAULT 0,
  score DECIMAL(14,8) NULL,
  rank_position INT UNSIGNED NULL,
  metrics JSON NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_arena_run_strategy (arena_run_id, strategy_id),
  KEY ix_arena_results_rank (arena_run_id, rank_position),
  CONSTRAINT fk_arena_results_run FOREIGN KEY (arena_run_id) REFERENCES arena_runs (id),
  CONSTRAINT fk_arena_results_strategy FOREIGN KEY (strategy_id) REFERENCES trading_strategies (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS system_settings (
  setting_key VARCHAR(80) NOT NULL,
  setting_value JSON NOT NULL,
  updated_by BIGINT UNSIGNED NULL,
  updated_at_utc DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (setting_key),
  CONSTRAINT fk_settings_user FOREIGN KEY (updated_by) REFERENCES app_users (id)
) ENGINE=InnoDB;

-- Seed only strategy metadata. No user credentials or market prices are inserted.
INSERT IGNORE INTO trading_strategies (strategy_key, display_name, version, description) VALUES
  ('MOMENTUM', 'Momentum', '1.0', 'Baseline momentum strategy'),
  ('MEAN_REVERSION', 'Mean Reversion', '1.0', 'Baseline mean-reversion strategy'),
  ('BREAKOUT', 'Breakout', '1.0', 'Baseline breakout strategy');
