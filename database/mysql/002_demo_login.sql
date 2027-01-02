-- MySQL/MariaDB demo login seed for XAMPP.
-- Run database/legacy-mysql-schema.sql first so quantx_ai.app_users exists.
-- Demo-only: MD5 is weak and should never be used for real credentials.

USE quantx_ai;

INSERT INTO app_users (email, password_hash, display_name, role, is_active)
VALUES (
  'demo@quantx.local',
  MD5('Test@1234'),
  'QUANTX Demo',
  'USER',
  1
)
ON DUPLICATE KEY UPDATE
  password_hash = VALUES(password_hash),
  is_active = VALUES(is_active);
