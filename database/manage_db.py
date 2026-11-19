"""로컬 face_web DB의 상태를 확인하고 빠진 테이블 생성과 SQL 실습 검증을 지원한다."""

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

from dotenv import dotenv_values
import pymysql


ROOT = Path(__file__).resolve().parents[1]
SETTINGS = dotenv_values(ROOT / 'backend' / '.env')
TABLES = ('persons', 'user_accounts', 'auth_sessions', 'person_face_templates', 'account_settings')


def tools_directory():
    """실제 사용자 폴더와 앱의 가상화된 저장 경로에서 MySQL 설치를 찾는다."""
    candidates = [Path.home() / 'AppData' / 'Local' / 'face-web-tools']
    candidates.append(Path.home() / 'AppData' / 'Local' / 'Packages' /
                      'OpenAI.Codex_2p2nqsd0c76g0' / 'LocalCache' / 'Local' / 'face-web-tools')
    if os.getenv('LOCALAPPDATA'):
        candidates.append(Path(os.environ['LOCALAPPDATA']) / 'face-web-tools')
    for candidate in candidates:
        if (candidate / 'face-web-credentials.json').is_file():
            return candidate
    raise FileNotFoundError('Project MySQL administrator credentials were not found.')


def connect(admin=False):
    if (SETTINGS.get('MYSQL_DATABASE') != 'face_web'
            or SETTINGS.get('MYSQL_HOST') != '127.0.0.1'):
        raise RuntimeError('Only the local face_web database is in scope.')
    username = SETTINGS.get('MYSQL_USER', 'face_app')
    password = SETTINGS.get('MYSQL_PASSWORD', '')
    if admin:
        credentials = tools_directory() / 'face-web-credentials.json'
        password = json.loads(credentials.read_text(encoding='utf-8'))['root_password']
        username = 'root'
    return pymysql.connect(
        host='127.0.0.1', port=int(SETTINGS.get('MYSQL_PORT', 3306)),
        user=username, password=password, database='face_web', charset='utf8mb4',
        cursorclass=pymysql.cursors.DictCursor, autocommit=False, connect_timeout=5,
    )


def counts(connection):
    """개별 인물 정보 대신 앱 테이블별 행 수만 확인한다."""
    result = {}
    with connection.cursor() as cursor:
        for table in TABLES:
            cursor.execute(
                'SELECT COUNT(*) AS n FROM information_schema.tables '
                'WHERE table_schema=DATABASE() AND table_name=%s', (table,),
            )
            if cursor.fetchone()['n']:
                # 테이블 이름은 프로그램에 정의된 TABLES에서만 가져온다.
                cursor.execute(f'SELECT COUNT(*) AS n FROM `{table}`')
                result[table] = cursor.fetchone()['n']
    return result


def backup():
    directory = tools_directory()
    credentials = json.loads(
        (directory / 'face-web-credentials.json').read_text(encoding='utf-8')
    )
    environment = os.environ.copy()
    environment['MYSQL_PWD'] = credentials['root_password']
    executable = directory / 'mysql-8.0.46-winx64' / 'bin' / 'mysqldump.exe'
    output = ROOT / 'database' / '.backups'
    output.mkdir(exist_ok=True)
    target = output / ('face_web_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f') + '.sql')
    subprocess.run(
        [str(executable), '--no-defaults', '--host=127.0.0.1',
         '--port=' + SETTINGS.get('MYSQL_PORT', '3306'), '--user=root',
         '--single-transaction', '--set-gtid-purged=OFF', '--no-tablespaces',
         '--default-character-set=utf8mb4', '--result-file=' + str(target), 'face_web'],
        env=environment, check=True, capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    print('Backup saved in private database/.backups.')


def apply():
    """기존 DB를 백업한 뒤 빠진 테이블만 생성한다."""
    connection = connect(admin=True)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT GET_LOCK('face_web_schema_migration', 10) AS locked")
            if cursor.fetchone()['locked'] != 1:
                raise RuntimeError('Another schema operation is running.')
            backup()  # MySQL의 DDL은 자동 커밋되므로 실행 전에 백업한다.
            schema = (ROOT / 'database' / 'schema.sql').read_text(encoding='utf-8-sig')
            schema = '\n'.join(
                line for line in schema.splitlines()
                if not line.lstrip().startswith('--')
            )
            for statement in schema.split(';'):
                if statement.strip():
                    cursor.execute(statement)
            cursor.execute("SELECT RELEASE_LOCK('face_web_schema_migration')")
        print('Missing application tables created; existing tables and rows retained.')
        print('Existing table columns are not automatically migrated. Run verify next.')
    finally:
        # 실패했을 때도 연결을 닫으면 매달린 마이그레이션 잠금이 풀린다.
        connection.close()


def expect_database_error(cursor, statement, values, expected_code):
    try:
        cursor.execute(statement, values)
    except pymysql.MySQLError as error:
        expected_codes = expected_code if isinstance(expected_code, tuple) else (expected_code,)
        if error.args[0] not in expected_codes:
            raise
    else:
        raise AssertionError('Invalid data was accepted.')


def verify():
    """가상 레코드로 SQL을 검증하고 모든 변경을 롤백한다."""
    connection = connect()
    marker = 'DB_TEST_' + uuid.uuid4().hex
    passed = []
    try:
        before = counts(connection)
        if set(before) != set(TABLES):
            raise RuntimeError('A required application table is missing.')
        with connection.cursor() as cursor:
            cursor.execute(
                'INSERT INTO persons '
                '(name,department,role,consent_given,consent_at,notice_version) '
                'VALUES (%s,%s,%s,1,UTC_TIMESTAMP(),%s)',
                (marker, '테스트학과', '학생', 'test-only'),
            )
            person_id = cursor.lastrowid
            cursor.execute(
                'SELECT id,department FROM persons WHERE name LIKE %s AND department=%s',
                (marker + '%', '테스트학과'),
            )
            row = cursor.fetchone()
            assert row['id'] == person_id and row['department'] == '테스트학과'
            passed.append('INSERT and keyword/department SELECT with Korean text')

            cursor.execute('UPDATE persons SET role=%s WHERE id=%s', ('대표', person_id))
            cursor.execute('SELECT role FROM persons WHERE id=%s', (person_id,))
            assert cursor.fetchone()['role'] == '대표'
            passed.append('UPDATE')

            cursor.execute(
                'INSERT INTO user_accounts(username,password_hash,access_role) '
                'VALUES(%s,%s,%s)', (marker, 'NOT_A_REAL_LOGIN_HASH', 'viewer'),
            )
            user_id = cursor.lastrowid
            token_hash = uuid.uuid4().hex + uuid.uuid4().hex
            cursor.execute(
                'INSERT INTO auth_sessions(token_hash,user_id,expires_at) '
                'VALUES(%s,%s,DATE_ADD(UTC_TIMESTAMP(),INTERVAL 1 MINUTE))',
                (token_hash, user_id),
            )
            cursor.execute(
                'SELECT u.id,COUNT(s.token_hash) AS session_count '
                'FROM user_accounts u LEFT JOIN auth_sessions s ON s.user_id=u.id '
                'WHERE u.id=%s GROUP BY u.id', (user_id,),
            )
            assert cursor.fetchone()['session_count'] == 1
            passed.append('Session INSERT and LEFT JOIN / GROUP BY / COUNT')

            expect_database_error(
                cursor, 'INSERT INTO persons(name,consent_given) VALUES(%s,1)',
                (marker,), 3819,
            )
            expect_database_error(
                cursor, 'INSERT INTO user_accounts(username,password_hash,access_role) '
                'VALUES(%s,%s,%s)', (marker + '_invalid', 'invalid', 'root'), 3819,
            )
            expect_database_error(
                cursor, 'INSERT INTO user_accounts(username,password_hash) VALUES(%s,%s)',
                (marker, 'invalid'), 1062,
            )
            expect_database_error(
                cursor, 'INSERT INTO auth_sessions(token_hash,user_id,expires_at) '
                'VALUES(%s,0,UTC_TIMESTAMP())', ('0' * 64,), (1216, 1452),
            )
            passed.append('Consent/role CHECK, username UNIQUE and session foreign key')

            cursor.execute('SELECT id FROM persons WHERE name=%s', ("' OR 1=1 --",))
            assert cursor.fetchone() is None
            passed.append('Bound SQL injection-like input')

            cursor.execute('DELETE FROM persons WHERE id=%s', (person_id,))
            cursor.execute('SELECT id FROM persons WHERE id=%s', (person_id,))
            assert cursor.fetchone() is None
            cursor.execute('DELETE FROM user_accounts WHERE id=%s', (user_id,))
            cursor.execute('SELECT token_hash FROM auth_sessions WHERE user_id=%s', (user_id,))
            assert cursor.fetchone() is None
            passed.append('DELETE and account-session CASCADE')
        connection.rollback()
        if counts(connection) != before:
            raise RuntimeError('Row counts changed; check concurrent requests before retrying.')
        passed.append('ROLLBACK: test rows not retained')
    finally:
        connection.rollback()
        connection.close()
    for description in passed:
        print('PASS', description)
    print(f'{len(passed)} checks passed.')


def status():
    connection = connect()
    try:
        current = counts(connection)
        for table in TABLES:
            count = current.get(table)
            print(f'{table}: {count} rows' if count is not None else f'{table}: missing')
    finally:
        connection.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('apply', 'verify', 'status'))
    arguments = parser.parse_args()
    try:
        {'apply': apply, 'verify': verify, 'status': status}[arguments.action]()
    except Exception as error:
        # 콘솔에는 오류 종류만 남기고 SQL 입력값이나 비밀번호는 출력하지 않는다.
        print(f'FAILED: {type(error).__name__}; check DB availability and schema.', file=sys.stderr)
        sys.exit(1)
