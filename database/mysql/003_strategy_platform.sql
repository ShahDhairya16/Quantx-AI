-- Multi-strategy platform. Backward compatible: adds tables/columns only, never drops data.
-- Apply with:  python -m app.migrate   (from backend/), or import in phpMyAdmin after 002.
-- Safe to run more than once on MySQL 8 and MariaDB 10.4+.

USE quantx_ai;

-- Cumulative adjustment factor per raw candle. adjusted price = raw price * adj_factor.
SET @ddl = IF(
  (SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'market_candles' AND COLUMN_NAME = 'adj_factor') = 0,
  'ALTER TABLE market_candles ADD COLUMN adj_factor DECIMAL(24,12) NOT NULL DEFAULT 1 AFTER volume',
  'DO 0');
PREPARE stmt FROM @ddl;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- DECIMAL(8,6) tops out below 100, which cannot hold scores such as an average RSI of 100.
ALTER TABLE trading_signals MODIFY score DECIMAL(20,8) NULL;

CREATE TABLE IF NOT EXISTS price_sync_state (
  instrument_id BIGINT UNSIGNED NOT NULL,
  adjusted TINYINT(1) NOT NULL,
  requested_from DATE NOT NULL,
  last_bar_date DATE NULL,
  synced_at_utc DATETIME(3) NOT NULL,
  last_error VARCHAR(500) NULL,
  PRIMARY KEY (instrument_id),
  CONSTRAINT fk_price_sync_instrument FOREIGN KEY (instrument_id) REFERENCES instruments (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS universe_members (
  universe VARCHAR(20) NOT NULL,
  symbol VARCHAR(40) NOT NULL,
  company VARCHAR(160) NOT NULL,
  source VARCHAR(80) NOT NULL,
  fetched_at_utc DATETIME(3) NOT NULL,
  PRIMARY KEY (universe, symbol)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS strategy_configurations (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id BIGINT UNSIGNED NOT NULL,
  strategy_id BIGINT UNSIGNED NOT NULL,
  parameters JSON NOT NULL,
  updated_at_utc DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (id),
  UNIQUE KEY uq_strategy_config_user (user_id, strategy_id),
  CONSTRAINT fk_strategy_config_user FOREIGN KEY (user_id) REFERENCES app_users (id),
  CONSTRAINT fk_strategy_config_strategy FOREIGN KEY (strategy_id) REFERENCES trading_strategies (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS strategy_executions (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  execution_uid CHAR(36) NOT NULL,
  strategy_id BIGINT UNSIGNED NOT NULL,
  user_id BIGINT UNSIGNED NULL,
  universe VARCHAR(20) NOT NULL,
  universe_source VARCHAR(80) NULL,
  requested_as_of DATE NULL,
  market_data_date DATE NULL,
  adjusted_prices TINYINT(1) NOT NULL DEFAULT 0,
  parameters JSON NOT NULL,
  parameters_hash CHAR(64) NOT NULL,
  status VARCHAR(20) NOT NULL DEFAULT 'RUNNING',
  total_stocks INT UNSIGNED NOT NULL DEFAULT 0,
  processed_stocks INT UNSIGNED NOT NULL DEFAULT 0,
  successful_stocks INT UNSIGNED NOT NULL DEFAULT 0,
  failed_stocks INT UNSIGNED NOT NULL DEFAULT 0,
  bullish_count INT UNSIGNED NOT NULL DEFAULT 0,
  bearish_count INT UNSIGNED NOT NULL DEFAULT 0,
  neutral_count INT UNSIGNED NOT NULL DEFAULT 0,
  error_details JSON NULL,
  started_at_utc DATETIME(3) NOT NULL,
  completed_at_utc DATETIME(3) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_strategy_execution_uid (execution_uid),
  KEY ix_executions_latest (strategy_id, universe, status, completed_at_utc),
  KEY ix_executions_reuse (strategy_id, universe, parameters_hash, market_data_date),
  CONSTRAINT fk_executions_strategy FOREIGN KEY (strategy_id) REFERENCES trading_strategies (id),
  CONSTRAINT fk_executions_user FOREIGN KEY (user_id) REFERENCES app_users (id)
) ENGINE=InnoDB;

-- One row per ranked stock: its rank plus every calculated value (metrics JSON).
CREATE TABLE IF NOT EXISTS strategy_rankings (
  execution_id BIGINT UNSIGNED NOT NULL,
  instrument_id BIGINT UNSIGNED NOT NULL,
  rank_position INT UNSIGNED NOT NULL,
  score DECIMAL(24,8) NOT NULL,
  signal_direction VARCHAR(10) NOT NULL,
  signal_label VARCHAR(120) NOT NULL,
  close_price DECIMAL(20,8) NOT NULL,
  data_date DATE NOT NULL,
  metrics JSON NOT NULL,
  PRIMARY KEY (execution_id, instrument_id),
  UNIQUE KEY uq_rankings_rank (execution_id, rank_position),
  KEY ix_rankings_signal (execution_id, signal_direction),
  CONSTRAINT fk_rankings_execution FOREIGN KEY (execution_id) REFERENCES strategy_executions (id) ON DELETE CASCADE,
  CONSTRAINT fk_rankings_instrument FOREIGN KEY (instrument_id) REFERENCES instruments (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS strategy_reports (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  execution_id BIGINT UNSIGNED NOT NULL,
  user_id BIGINT UNSIGNED NULL,
  report_format VARCHAR(8) NOT NULL,
  file_name VARCHAR(200) NOT NULL,
  file_size INT UNSIGNED NOT NULL,
  sha256 CHAR(64) NOT NULL,
  generated_at_utc DATETIME(3) NOT NULL,
  PRIMARY KEY (id),
  KEY ix_reports_execution (execution_id),
  CONSTRAINT fk_reports_execution FOREIGN KEY (execution_id) REFERENCES strategy_executions (id) ON DELETE CASCADE,
  CONSTRAINT fk_reports_user FOREIGN KEY (user_id) REFERENCES app_users (id)
) ENGINE=InnoDB;
