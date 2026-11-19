인물 정보 관리 DB

MySQL 8.0.16 이상 / DB 이름 face_web / utf8mb4 / InnoDB

테이블
  persons: 이름, 학과, 역할, 정보 등록 동의 여부·시각·안내문 버전
  user_accounts: 로그인명, 비밀번호 해시, admin/viewer 권한, 활성 상태
  auth_sessions: 세션 토큰의 해시, 계정 ID, 만료 시각
  account_settings: 계정별 복구 이메일, 서약 버전·시각, 비밀번호 재설정 토큰 해시·만료 시각
  person_face_templates: 인물별 모델 ID, 암호화된 얼굴 특징, 동의 버전·시각

이름은 중복될 수 있으므로 persons.id로 인물을 구분한다.
persons.role은 학생·교수 같은 역할이며 로그인 권한과 별개다.
동의 기본값은 false이다. 웹 조회는 동의한 인물만 반환한다.
직접 SQL로 연습 데이터를 넣으면 기본적으로 웹 검색에 나오지 않는다.
실제 등록은 웹에서 참가자 동의를 확인한 뒤 진행한다.
계정 삭제 시 해당 계정의 세션은 외래 키의 CASCADE 규칙으로 함께 삭제된다.

프로젝트 폴더에서 실행
  .\backend\.venv-windows\Scripts\python.exe .\database\manage_db.py status
    현재 앱에서 사용하는 테이블과 행 수를 확인한다.
  .\backend\.venv-windows\Scripts\python.exe .\database\manage_db.py verify
    가상 데이터로 CRUD, 검색, JOIN, 제약 조건을 검사하고 ROLLBACK한다.
    실제 레코드는 보존되지만 AUTO_INCREMENT 번호에는 빈 구간이 생길 수 있다.
  .\backend\.venv-windows\Scripts\python.exe .\database\manage_db.py apply
    기존 DB를 백업한 뒤 빠진 테이블을 생성한다. 기존 테이블 구조를 자동 변경하지 않는다.
    이 명령은 설치 관리자 자격 증명과 mysqldump를 사용한다.

신규 DB와 기존 DB
  schema.sql은 위의 다섯 테이블을 생성한다. DROP, TRUNCATE 문은 없다.
  CREATE TABLE IF NOT EXISTS는 기존 테이블의 컬럼을 변경하지 않는다.
  기존 DB에 남아 있는 이전 기능의 테이블과 데이터는 이번 코드 정리에서 변경하지 않는다.
  기존 DB 백업도 database/.backups에 보존한다. 백업에는 개인정보가 포함될 수 있다.
  데이터 정리나 구조 변경이 필요하면 백업을 확인하고 별도 작업으로 진행한다.

SQL 확인
  example_queries.sql: 조건 검색, GROUP BY, LEFT JOIN, 롤백되는 CRUD 예시
  backend/api_queries.py: 웹에서 실제 실행하는 파라미터 바인딩 SQL
  계정 face_app에는 face_web의 SELECT, INSERT, UPDATE, DELETE 권한만 부여한다.
  조회 계정은 웹에서 가입하며, 관리자 계정은 backend/manage.py로 생성한다. 웹 비밀번호 찾기는 등록한 복구 이메일을 사용한다.
