-- IntelliJ 또는 MySQL 콘솔에서 실행하는 수업용 SQL 예제.
USE face_web;
SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci;

-- 앱에 연결된 테이블 정의를 확인한다.
DESCRIBE persons;
DESCRIBE user_accounts;
DESCRIBE auth_sessions;
DESCRIBE account_settings;
DESCRIBE person_face_templates;

-- 이름·학과·역할 통합 검색과 선택 학과 필터를 적용한다.
SET @search = '';
SET @department = '';
SELECT id, name, department, role, created_at
FROM persons
WHERE consent_given = 1
  AND (name LIKE CONCAT('%', @search, '%')
    OR department LIKE CONCAT('%', @search, '%')
    OR role LIKE CONCAT('%', @search, '%'))
  AND (@department = '' OR department = @department)
ORDER BY id DESC
LIMIT 100;

-- GROUP BY로 동의한 인물의 학과별 인원수를 구한다.
SELECT department, COUNT(*) AS person_count
FROM persons
WHERE consent_given = 1
GROUP BY department
ORDER BY person_count DESC, department;

-- LEFT JOIN으로 활성 세션이 없는 계정도 0건으로 집계한다.
SELECT u.id, u.username, u.access_role, COUNT(s.token_hash) AS active_sessions
FROM user_accounts AS u
LEFT JOIN auth_sessions AS s
  ON s.user_id = u.id AND s.expires_at > UTC_TIMESTAMP()
GROUP BY u.id, u.username, u.access_role
ORDER BY u.id;

-- 가상 인물의 INSERT / SELECT / UPDATE / DELETE를 연습하고 마지막에 롤백한다.
START TRANSACTION;
INSERT INTO persons (name, department, role)
VALUES ('SQL 연습용 가상 인물', '연습학과', '학생');
SET @practice_id = LAST_INSERT_ID();
SELECT id, name, department, role FROM persons WHERE id = @practice_id;
UPDATE persons SET role = '연습 대표' WHERE id = @practice_id;
SELECT id, name, department, role FROM persons WHERE id = @practice_id;
DELETE FROM persons WHERE id = @practice_id;
ROLLBACK;
