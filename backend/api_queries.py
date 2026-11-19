"""화면 기능에서 사용하는 주요 SQL. 사용자 입력은 execute의 매개변수로 바인딩한다."""

# 로그인 계정과 유효한 세션 조회.
ACCOUNT = '''
SELECT u.id, u.username, u.password_hash, u.access_role, u.is_active, a.pledge_version AS accepted_version
FROM user_accounts u LEFT JOIN account_settings a ON a.user_id = u.id
WHERE u.username = %s
'''

LOCK_ACCOUNT_FOR_LOGIN = 'SELECT password_hash, is_active FROM user_accounts WHERE id=%s FOR UPDATE'

SESSION = '''
SELECT u.id, u.username, u.access_role, a.pledge_version AS accepted_version
FROM auth_sessions AS s
JOIN user_accounts AS u ON u.id = s.user_id
LEFT JOIN account_settings a ON a.user_id = u.id
WHERE s.token_hash = %s AND s.expires_at > UTC_TIMESTAMP() AND u.is_active = 1
'''

DELETE_SESSION = 'DELETE FROM auth_sessions WHERE token_hash = %s'
DELETE_EXPIRED_SESSIONS = 'DELETE FROM auth_sessions WHERE expires_at <= UTC_TIMESTAMP()'
INSERT_SESSION = '''
INSERT INTO auth_sessions (token_hash, user_id, expires_at)
VALUES (%s, %s, DATE_ADD(UTC_TIMESTAMP(), INTERVAL 60 MINUTE))
'''

# 동의한 인물 검색 및 정보 변경.
SEARCH_PERSONS = '''
SELECT p.id, p.name, p.department, p.role, p.created_at,
       EXISTS(SELECT 1 FROM person_face_templates f WHERE f.person_id = p.id) AS face_registered
FROM persons p
WHERE consent_given = 1
  AND (name LIKE %s OR department LIKE %s OR role LIKE %s)
  AND (%s = '' OR department = %s)
ORDER BY p.id DESC LIMIT 100
'''

PERSON = '''
SELECT id, name, department, role, created_at
FROM persons WHERE id = %s AND consent_given = 1
'''

LOCK_PERSON = 'SELECT id FROM persons WHERE id = %s FOR UPDATE'
INSERT_PERSON = '''
INSERT INTO persons (name, department, role, consent_given, consent_at, notice_version)
VALUES (%s, %s, %s, 1, UTC_TIMESTAMP(), %s)
'''
UPDATE_PERSON = 'UPDATE persons SET name = %s, department = %s, role = %s WHERE id = %s'
DELETE_PERSON = 'DELETE FROM persons WHERE id = %s'

# 인물당 하나의 얼굴 특징을 저장하고, 같은 모델의 특징만 비교한다.
LOCK_CONSENTING_PERSON = 'SELECT id FROM persons WHERE id = %s AND consent_given = 1 FOR UPDATE'
COUNT_FACE_TEMPLATES = '''
SELECT COUNT(*) AS total FROM person_face_templates f
JOIN persons p ON p.id = f.person_id WHERE f.model_id = %s AND p.consent_given = 1
'''
UPSERT_FACE_TEMPLATE = '''
INSERT INTO person_face_templates (person_id, model_id, embedding_cipher, notice_version, consent_at)
VALUES (%s, %s, %s, %s, UTC_TIMESTAMP())
ON DUPLICATE KEY UPDATE model_id = VALUES(model_id), embedding_cipher = VALUES(embedding_cipher),
  notice_version = VALUES(notice_version), consent_at = UTC_TIMESTAMP()
'''
DELETE_FACE_TEMPLATE = 'DELETE FROM person_face_templates WHERE person_id = %s'
FACE_CANDIDATES = '''
SELECT f.person_id, f.embedding_cipher FROM person_face_templates f
JOIN persons p ON p.id = f.person_id WHERE f.model_id = %s AND p.consent_given = 1
'''
MATCHED_PERSON = '''
SELECT p.id, p.name, p.department, p.role, p.created_at FROM persons p
JOIN person_face_templates f ON f.person_id = p.id
WHERE p.id = %s AND f.model_id = %s AND f.embedding_cipher = %s AND p.consent_given = 1
'''
