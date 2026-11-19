-- MySQL 8.0.16 이상. 스키마를 다시 실행하면 빠진 테이블만 생성한다.
CREATE DATABASE IF NOT EXISTS face_web
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE face_web;

-- 인물 기본 정보와 공개 조회에 필요한 동의 기록.
CREATE TABLE IF NOT EXISTS persons (
  id INT PRIMARY KEY AUTO_INCREMENT,
  name VARCHAR(100) NOT NULL,
  department VARCHAR(100) NOT NULL DEFAULT '',
  role VARCHAR(100) NOT NULL DEFAULT '',
  consent_given BOOLEAN NOT NULL DEFAULT FALSE,
  consent_at DATETIME NULL,
  notice_version VARCHAR(32) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT chk_person_consent CHECK (
    consent_given IN (0, 1) AND
    (consent_given = 0 OR (consent_at IS NOT NULL AND notice_version IS NOT NULL))
  ),
  INDEX idx_persons_department (department)
) ENGINE=InnoDB;

-- 인물별로 교체할 수 있는 암호화된 buffalo_l 특징값.
CREATE TABLE IF NOT EXISTS person_face_templates (
  person_id INT PRIMARY KEY,
  model_id VARCHAR(64) NOT NULL,
  embedding_cipher VARBINARY(4096) NOT NULL,
  notice_version VARCHAR(32) NOT NULL,
  consent_at DATETIME NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_face_template_person FOREIGN KEY (person_id)
    REFERENCES persons(id) ON DELETE CASCADE,
  INDEX idx_face_template_model (model_id)
) ENGINE=InnoDB;

-- 앱에서 사용하는 접근 권한은 user_accounts.access_role에 기록한다.
CREATE TABLE IF NOT EXISTS user_accounts (
  id INT PRIMARY KEY AUTO_INCREMENT,
  username VARCHAR(64) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  access_role VARCHAR(16) NOT NULL DEFAULT 'viewer',
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_account_username (username),
  CONSTRAINT chk_account_role CHECK (access_role IN ('admin', 'viewer')),
  CONSTRAINT chk_account_active CHECK (is_active IN (0, 1))
) ENGINE=InnoDB;

-- 로그인 쿠키의 세션 토큰은 해시로 저장하고 만료 시각을 검사한다.
CREATE TABLE IF NOT EXISTS auth_sessions (
  token_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
  user_id INT NOT NULL,
  expires_at DATETIME NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_session_user FOREIGN KEY (user_id)
    REFERENCES user_accounts(id) ON DELETE CASCADE,
  INDEX idx_session_expiry (expires_at)
) ENGINE=InnoDB;

-- 복구 이메일과 이용 서약, 일회용 링크는 계정별 선택 설정으로 관리한다.
CREATE TABLE IF NOT EXISTS account_settings (
  user_id INT PRIMARY KEY,
  recovery_email VARCHAR(254) CHARACTER SET ascii COLLATE ascii_general_ci NULL,
  pledge_version VARCHAR(48) NULL,
  pledged_at DATETIME NULL,
  reset_token_hash CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL,
  reset_expires_at DATETIME NULL,
  UNIQUE KEY uq_settings_email (recovery_email),
  UNIQUE KEY uq_settings_reset (reset_token_hash),
  CONSTRAINT fk_settings_account FOREIGN KEY (user_id)
    REFERENCES user_accounts(id) ON DELETE CASCADE
) ENGINE=InnoDB;
