-- Arena: portfolio battles between strategies, and paper-trading seasons between AI models.
-- Backward compatible: adds tables and columns and relaxes two NOT NULLs. Never drops data.
-- Apply with:  python -m app.migrate   (from backend/). Safe to run more than once.

USE quantx_ai;

SET @ddl = IF(
  (SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'arena_runs' AND COLUMN_NAME = 'run_uid') = 0,
  'ALTER TABLE arena_runs
     MODIFY instrument_id BIGINT UNSIGNED NULL,
     ADD COLUMN run_uid CHAR(36) NULL,
     ADD COLUMN universe VARCHAR(20) NULL,
     ADD COLUMN parameters JSON NULL,
     ADD COLUMN parameters_hash CHAR(64) NULL,
     ADD COLUMN adjusted_prices TINYINT(1) NOT NULL DEFAULT 0,
     ADD COLUMN stage VARCHAR(80) NULL,
     ADD COLUMN processed_steps INT UNSIGNED NOT NULL DEFAULT 0,
     ADD COLUMN total_steps INT UNSIGNED NOT NULL DEFAULT 0,
     ADD COLUMN summary JSON NULL,
     ADD COLUMN error_detail VARCHAR(1000) NULL,
     ADD UNIQUE KEY uq_arena_run_uid (run_uid)',
  'DO 0');
PREPARE stmt FROM @ddl;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @ddl = IF(
  (SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'arena_results' AND COLUMN_NAME = 'contestant_key') = 0,
  'ALTER TABLE arena_results
     MODIFY strategy_id BIGINT UNSIGNED NULL,
     ADD COLUMN contestant_key VARCHAR(40) NULL,
     ADD COLUMN equity_curve JSON NULL,
     ADD COLUMN trades JSON NULL,
     ADD UNIQUE KEY uq_arena_run_contestant (arena_run_id, contestant_key)',
  'DO 0');
PREPARE stmt FROM @ddl;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

CREATE TABLE IF NOT EXISTS arena_seasons (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  season_uid CHAR(36) NOT NULL,
  user_id BIGINT UNSIGNED NOT NULL,
  universe VARCHAR(20) NOT NULL,
  starting_capital DECIMAL(20,4) NOT NULL,
  status VARCHAR(12) NOT NULL DEFAULT 'ACTIVE',
  run_status VARCHAR(12) NOT NULL DEFAULT 'IDLE',
  run_message VARCHAR(500) NULL,
  run_started_at_utc DATETIME(3) NULL,
  start_date DATE NULL,
  last_market_date DATE NULL,
  created_at_utc DATETIME(3) NOT NULL,
  ended_at_utc DATETIME(3) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_arena_season_uid (season_uid),
  KEY ix_arena_season_user (user_id, status),
  CONSTRAINT fk_arena_season_user FOREIGN KEY (user_id) REFERENCES app_users (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS arena_agents (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  season_id BIGINT UNSIGNED NOT NULL,
  provider VARCHAR(20) NOT NULL,
  display_name VARCHAR(60) NOT NULL,
  model VARCHAR(100) NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_arena_agent (season_id, provider),
  CONSTRAINT fk_arena_agent_season FOREIGN KEY (season_id) REFERENCES arena_seasons (id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Only decisions are stored. Holdings and results are always recalculated from them and from
-- stored prices, so nothing a model writes can change its own score.
CREATE TABLE IF NOT EXISTS arena_decisions (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  agent_id BIGINT UNSIGNED NOT NULL,
  market_date DATE NOT NULL,
  status VARCHAR(10) NOT NULL,
  outlook VARCHAR(1000) NULL,
  orders JSON NOT NULL,
  rejected JSON NOT NULL,
  attempts INT UNSIGNED NOT NULL DEFAULT 1,
  input_tokens INT UNSIGNED NULL,
  output_tokens INT UNSIGNED NULL,
  latency_ms INT UNSIGNED NULL,
  error_detail VARCHAR(500) NULL,
  decided_at_utc DATETIME(3) NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_arena_decision (agent_id, market_date),
  CONSTRAINT fk_arena_decision_agent FOREIGN KEY (agent_id) REFERENCES arena_agents (id) ON DELETE CASCADE
) ENGINE=InnoDB;
