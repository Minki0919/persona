"""인증, 인물 관리, 얼굴 인식을 별도로 만든 임시 MySQL DB에서 검증한다."""

import json
from email import policy
from email.parser import BytesParser
from io import BytesIO
import os
from pathlib import Path
import re
import secrets
import tempfile
import unittest
import uuid
from unittest.mock import patch

import pymysql
from werkzeug.security import generate_password_hash

from api import create_app
from db import transaction
from security import initialize_secrets, load_session_secret
from cryptography.fernet import Fernet
import numpy as np
from PIL import Image, ImageEnhance
from face_engine import FaceError, choose_match, decode_image, normalize
from routes.faces import FACE_NOTICE


def test_credentials_path():
    explicit = os.getenv('MYSQL_TEST_CREDENTIALS_FILE')
    if explicit:
        return Path(explicit)
    candidates = [
        Path.home() / 'AppData' / 'Local' / 'face-web-tools' / 'face-web-credentials.json',
        Path.home() / 'AppData' / 'Local' / 'Packages' / 'OpenAI.Codex_2p2nqsd0c76g0' / 'LocalCache' / 'Local' / 'face-web-tools' / 'face-web-credentials.json',
    ]
    if os.getenv('LOCALAPPDATA'):
        candidates.append(Path(os.environ['LOCALAPPDATA']) / 'face-web-tools' / 'face-web-credentials.json')
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise RuntimeError('테스트용 MySQL 관리자 자격 파일 경로를 MYSQL_TEST_CREDENTIALS_FILE에 설정하세요.')


class SecretTests(unittest.TestCase):
    def test_initialize_and_preserve_existing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'secrets.json'
            with patch.dict(os.environ, {'FACE_WEB_SECRETS_FILE': str(path)}):
                initialize_secrets()
                original = path.read_bytes()
                self.assertGreaterEqual(len(load_session_secret()), 32)
                initialize_secrets()
                self.assertEqual(path.read_bytes(), original)

    def test_existing_secret_with_extra_fields(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'secrets.json'
            content = json.dumps({'session_secret': 's' * 64, 'legacy_key': 'keep'})
            path.write_text(content, encoding='utf-8')
            with patch.dict(os.environ, {'FACE_WEB_SECRETS_FILE': str(path)}):
                self.assertEqual(load_session_secret(), 's' * 64)
                initialize_secrets()
                self.assertEqual(path.read_text(encoding='utf-8'), content)

    def test_invalid_secret_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'secrets.json'
            with patch.dict(os.environ, {'FACE_WEB_SECRETS_FILE': str(path)}):
                for content in ('[]', '{bad', '{"session_secret":"short"}'):
                    path.write_text(content, encoding='utf-8')
                    with self.assertRaises(RuntimeError):
                        load_session_secret()


class BackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        credentials = json.loads(test_credentials_path().read_text(encoding='utf-8'))
        cls.database = 'face_web_test_' + uuid.uuid4().hex[:16]
        cls.admin = pymysql.connect(
            host='127.0.0.1', port=int(os.getenv('MYSQL_TEST_PORT', '3306')),
            user='root', password=credentials['root_password'], charset='utf8mb4',
            autocommit=True,
        )
        cls.addClassCleanup(cls.admin.close)
        cls.created = False
        cls.addClassCleanup(cls.drop_test_database)
        # 실제 서비스 DB에서 실행될 CREATE DATABASE와 USE 문을 건너뛴다.
        with cls.admin.cursor() as cursor:
            cursor.execute(f'CREATE DATABASE `{cls.database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
            cls.created = True
            cursor.execute(f'USE `{cls.database}`')
            schema = (Path(__file__).resolve().parents[1] / 'database' / 'schema.sql').read_text(encoding='utf-8-sig')
            sql_text = '\n'.join(line for line in schema.splitlines() if not line.lstrip().startswith('--'))
            for statement in sql_text.split(';'):
                statement = statement.strip()
                if statement and not statement.upper().startswith(('CREATE DATABASE', 'USE ')):
                    cursor.execute(statement)
        cls.password = secrets.token_urlsafe(20)
        cls.password_hash = generate_password_hash(cls.password)
        cls.config = {
            'TESTING': True,
            'SECRET_KEY': secrets.token_hex(32),
            'MYSQL_HOST': '127.0.0.1',
            'MYSQL_PORT': int(os.getenv('MYSQL_TEST_PORT', '3306')),
            'MYSQL_USER': 'root',
            'MYSQL_PASSWORD': credentials['root_password'],
            'MYSQL_DATABASE': cls.database,
            'FACE_ENCRYPTION_KEY': Fernet.generate_key(),
        }

    @classmethod
    def drop_test_database(cls):
        if cls.created:
            if not re.fullmatch(r'face_web_test_[0-9a-f]{16}', cls.database):
                raise RuntimeError('임시 테스트 DB 이름 검증에 실패했습니다.')
            with cls.admin.cursor() as cursor:
                cursor.execute(f'DROP DATABASE `{cls.database}`')

    def setUp(self):
        with self.admin.cursor() as cursor:
            for table in ('auth_sessions', 'persons', 'user_accounts'):
                cursor.execute(f'DELETE FROM `{table}`')
            for username, role in (('admin_test', 'admin'), ('viewer_test', 'viewer')):
                cursor.execute(
                    'INSERT INTO user_accounts (username,password_hash,access_role) VALUES (%s,%s,%s)',
                    (username, self.password_hash, role),
                )
        self.app = create_app(self.config)
        self.client = self.app.test_client()
        self.csrf = self.client.get('/api/auth/csrf').json['csrf_token']

    def headers(self):
        return {'X-CSRF-Token': self.csrf}

    def login(self, username='admin_test', pledge=True):
        response = self.client.post('/api/auth/login', json={
            'username': username, 'password': self.password,
        }, headers=self.headers())
        self.assertEqual(response.status_code, 200, response.json)
        self.csrf = response.json['csrf_token']
        if pledge and not response.json['user']['pledge_accepted']:
            agreed = self.client.post('/api/auth/pledge', json={
                'accepted': True, 'pledge_version': response.json['user']['pledge_version'],
            }, headers=self.headers())
            self.assertEqual(agreed.status_code, 200, agreed.json)

    def register(self, **overrides):
        payload = {
            'name': '가상 테스트', 'department': '항공SW', 'role': '학생',
            'consent': True, 'notice_version': self.app.config['NOTICE_VERSION'],
            **overrides,
        }
        return self.client.post('/api/persons', json=payload, headers=self.headers())

    def test_auth_csrf_logout_replay(self):
        self.assertEqual(self.client.get('/api/persons').status_code, 401)
        missing_csrf = self.client.post('/api/auth/login', json={})
        self.assertEqual(missing_csrf.status_code, 403)
        self.assertEqual(missing_csrf.json['code'], 'csrf_invalid')
        old_csrf = self.csrf
        self.login()
        self.assertNotEqual(self.csrf, old_csrf)
        self.assertEqual(self.client.get('/api/auth/me').json['user']['access_role'], 'admin')
        cookie = self.client.get_cookie('session').value
        self.assertEqual(self.client.post('/api/auth/logout', headers=self.headers()).status_code, 200)
        self.client.set_cookie('session', cookie)
        self.assertEqual(self.client.get('/api/auth/me').status_code, 401)

    def test_crud_and_search(self):
        self.login()
        response = self.register(name='  가상 테스트  ')
        self.assertEqual(response.status_code, 201, response.json)
        person_id = response.json['id']
        self.assertEqual(self.client.get(f'/api/persons/{person_id}').json['name'], '가상 테스트')
        self.assertEqual(len(self.client.get('/api/persons', query_string={'q': '가상', 'department': '항공SW'}).json), 1)
        self.assertEqual(self.client.get('/api/persons?department=없는학과').json, [])
        self.assertEqual(self.client.get('/api/persons', query_string={'q': "' OR 1=1--"}).json, [])
        update = self.client.put(f'/api/persons/{person_id}', json={
            'name': '수정', 'department': '컴퓨터', 'role': '조교',
        }, headers=self.headers())
        self.assertEqual(update.status_code, 200)
        self.assertEqual(self.client.get(f'/api/persons/{person_id}').json['role'], '조교')
        unchanged = self.client.put(f'/api/persons/{person_id}', json={
            'name': '수정', 'department': '컴퓨터', 'role': '조교',
        }, headers=self.headers())
        self.assertEqual(unchanged.status_code, 200)
        self.assertEqual(self.client.delete(f'/api/persons/{person_id}', headers=self.headers()).status_code, 200)
        self.assertEqual(self.client.get(f'/api/persons/{person_id}').status_code, 404)
        self.assertEqual(self.client.delete(f'/api/persons/{person_id}', headers=self.headers()).status_code, 404)

    def test_existing_account_pledge_gate_and_version(self):
        self.login(pledge=False)
        user = self.client.get('/api/auth/me').json['user']
        self.assertFalse(user['pledge_accepted'])
        for path in ('/api/persons', '/api/face/status'):
            blocked = self.client.get(path)
            self.assertEqual(blocked.status_code, 403)
            self.assertEqual(blocked.json['code'], 'pledge_required')
        old = self.client.post('/api/auth/pledge', json={'accepted': True, 'pledge_version': 'old'},
                               headers=self.headers())
        self.assertEqual(old.status_code, 400)
        self.login()
        self.assertTrue(self.client.get('/api/auth/me').json['user']['pledge_accepted'])
        self.assertEqual(self.client.get('/api/persons').status_code, 200)

    def test_public_signup_and_one_time_password_mail(self):
        with tempfile.TemporaryDirectory() as directory:
            self.app.config.update(RECOVERY_MAIL_MODE='local', RECOVERY_MAILBOX=directory,
                                   PUBLIC_APP_URL='http://127.0.0.1:5173')
            body = {'username': 'student_one', 'email': 'Student.One@example.org',
                    'password': 'original-testing-pass', 'access_role': 'admin'}
            self.assertEqual(self.client.post('/api/auth/signup', json=body).status_code, 403)
            self.assertEqual(self.client.post('/api/auth/signup', json=body, headers=self.headers()).status_code, 201)
            duplicate = {**body, 'username': 'duplicate_email'}
            self.assertEqual(self.client.post('/api/auth/signup', json=duplicate, headers=self.headers()).status_code, 409)
            with self.admin.cursor() as cursor:
                cursor.execute('SELECT COUNT(*) FROM user_accounts WHERE username=%s', ('duplicate_email',))
                self.assertEqual(cursor.fetchone()[0], 0)
            signed = self.client.post('/api/auth/login', json=body, headers=self.headers())
            self.assertEqual(signed.json['user']['access_role'], 'viewer')
            self.csrf = signed.json['csrf_token']
            def forgot(email):
                return self.client.post('/api/auth/password/forgot', json={'email': email},
                                        headers=self.headers())
            def reset(token):
                return self.client.post('/api/auth/password/reset',
                                        json={'token': token, 'password': 'replacement-password'},
                                        headers=self.headers())
            unknown = forgot('unknown@example.org')
            sent = forgot(body['email'])
            self.assertEqual(unknown.json, sent.json)
            self.assertEqual(sent.status_code, 202)
            self.assertEqual(sent.json['delivery'], 'local')
            files = list(Path(directory).glob('*.eml'))
            self.assertEqual(len(files), 1)
            mail = BytesParser(policy=policy.default).parsebytes(files[0].read_bytes())
            token = re.search(r'127\.0\.0\.1:5173/#reset-password\?token=([A-Za-z0-9_-]+)',
                              mail.get_body().get_content()).group(1)
            self.assertNotIn(token, str(sent.json))
            self.assertEqual(reset(token).status_code, 200)
            self.assertEqual(reset(token).status_code, 400)
            self.assertEqual(self.client.get('/api/auth/me').status_code, 401)
            self.csrf = self.client.get('/api/auth/csrf').json['csrf_token']
            self.assertEqual(self.client.post('/api/auth/login', json=body, headers=self.headers()).status_code, 401)
            body['password'] = 'replacement-password'
            self.assertEqual(self.client.post('/api/auth/login', json=body, headers=self.headers()).status_code, 200)

    def test_viewer_can_read_but_cannot_write(self):
        self.login()
        person_id = self.register().json['id']
        self.login('viewer_test')
        self.assertEqual(self.client.get(f'/api/persons/{person_id}').status_code, 200)
        self.assertEqual(self.register().status_code, 403)
        self.assertEqual(self.client.put(f'/api/persons/{person_id}', json={'name': 'blocked'}, headers=self.headers()).status_code, 403)
        self.assertEqual(self.client.delete(f'/api/persons/{person_id}', headers=self.headers()).status_code, 403)

    def test_consent_and_input_validation(self):
        self.login()
        for overrides in ({'consent': False}, {'consent': 'true'}, {'notice_version': 'old'},
                          {'name': ' '}, {'name': 1}, {'role': None}, {'department': 'x' * 101}):
            with self.subTest(overrides=overrides):
                self.assertEqual(self.register(**overrides).status_code, 400)
        self.assertEqual(self.client.post('/api/persons', json=[], headers=self.headers()).status_code, 400)
        self.assertEqual(self.client.get('/api/persons', query_string={'q': 'x' * 101}).status_code, 400)
        self.assertEqual(self.client.post('/api/persons', json={'name': 'x' * (16 * 1024)}, headers=self.headers()).status_code, 413)
        self.assertEqual(self.client.get('/api/persons').json, [])

    def test_nonconsenting_person_hidden(self):
        self.login()
        person_id = self.register().json['id']
        with self.admin.cursor() as cursor:
            cursor.execute('UPDATE persons SET consent_given=0 WHERE id=%s', (person_id,))
        self.assertEqual(self.client.get('/api/persons').json, [])
        self.assertEqual(self.client.get(f'/api/persons/{person_id}').status_code, 404)

    def test_expired_and_disabled_sessions(self):
        self.login()
        with self.admin.cursor() as cursor:
            cursor.execute('UPDATE auth_sessions SET expires_at=UTC_TIMESTAMP()-INTERVAL 1 SECOND')
        self.assertEqual(self.client.get('/api/auth/me').status_code, 401)
        self.csrf = self.client.get('/api/auth/csrf').json['csrf_token']
        self.login()
        with self.admin.cursor() as cursor:
            cursor.execute("UPDATE user_accounts SET is_active=0 WHERE username='admin_test'")
        self.assertEqual(self.client.get('/api/auth/me').status_code, 401)
        self.csrf = self.client.get('/api/auth/csrf').json['csrf_token']
        response = self.client.post('/api/auth/login', json={
            'username': 'admin_test', 'password': self.password,
        }, headers=self.headers())
        self.assertEqual(response.status_code, 401)

    def test_login_throttle(self):
        for _ in range(10):
            response = self.client.post('/api/auth/login', json={
                'username': 'missing', 'password': 'wrong',
            }, headers=self.headers())
            self.assertEqual(response.status_code, 401)
        response = self.client.post('/api/auth/login', json={
            'username': 'missing', 'password': 'wrong',
        }, headers=self.headers())
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers['Retry-After'], '300')

    def test_transaction_rolls_back(self):
        with self.app.app_context():
            with self.assertRaises(RuntimeError):
                with transaction() as cursor:
                    cursor.execute('INSERT INTO persons (name) VALUES (%s)', ('rollback',))
                    raise RuntimeError('intentional rollback')
        with self.admin.cursor() as cursor:
            cursor.execute('SELECT COUNT(*) FROM persons')
            self.assertEqual(cursor.fetchone()[0], 0)

    def test_removed_routes_and_health(self):
        self.login()
        for path in ('/api/recognize', '/api/persons/1/faces'):
            self.assertEqual(self.client.post(path, json={}, headers=self.headers()).status_code, 404)
        for path in ('/api/events', '/api/stats'):
            self.assertEqual(self.client.get(path).status_code, 404)
        health = self.client.get('/api/health')
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json['status'], 'ok')
        self.assertEqual(health.headers['Cache-Control'], 'no-store')
        with patch('api.transaction', side_effect=pymysql.OperationalError(2003, 'private connection detail')):
            unavailable = self.client.get('/api/health')
        self.assertEqual(unavailable.status_code, 503)
        self.assertNotIn('private connection detail', unavailable.get_data(as_text=True))

    def face_upload(self, path, content=b'test-double', consent=True):
        return self.client.post(path, data={
            'image': (BytesIO(content), 'face.jpg'),
            'consent': 'true' if consent else 'false', 'notice_version': FACE_NOTICE,
        }, headers=self.headers(), content_type='multipart/form-data')

    def test_face_enrollment_lookup_encryption_and_delete(self):
        self.login()
        person_id = self.register().json['id']
        vector = np.zeros(512, dtype=np.float32)
        vector[0] = 1
        # 권한과 암호화 테스트에서는 고정 특징값을 사용해 모델 추론을 분리한다.
        with patch.object(self.app.extensions['face_engine'], 'extract_with_landmarks', return_value=(vector, None)):
            self.assertEqual(self.face_upload(f'/api/persons/{person_id}/face', consent=False).status_code, 400)
            enrolled = self.face_upload(f'/api/persons/{person_id}/face')
            self.assertEqual(enrolled.status_code, 201, enrolled.json)
            self.assertTrue(self.client.get('/api/persons').json[0]['face_registered'])
            with self.admin.cursor() as cursor:
                cursor.execute('SELECT embedding_cipher FROM person_face_templates WHERE person_id=%s', (person_id,))
                encrypted = bytes(cursor.fetchone()[0])
            self.assertNotEqual(encrypted, vector.tobytes())
            self.assertEqual(Fernet(self.config['FACE_ENCRYPTION_KEY']).decrypt(encrypted), vector.astype('<f4').tobytes())
            self.login('viewer_test')
            self.assertEqual(self.face_upload(f'/api/persons/{person_id}/face').status_code, 403)
            matched = self.face_upload('/api/face/recognize')
            self.assertEqual(matched.status_code, 200, matched.json)
            self.assertEqual(matched.json['person']['id'], person_id)
            self.assertEqual(matched.json['person']['department'], '항공SW')
            self.assertNotIn('embedding', json.dumps(matched.json))
            with self.admin.cursor() as cursor:
                cursor.execute('UPDATE persons SET consent_given=0 WHERE id=%s', (person_id,))
            hidden = self.face_upload('/api/face/recognize')
            self.assertFalse(hidden.json['matched'])
            self.assertIsNone(hidden.json['person'])
            with self.admin.cursor() as cursor:
                cursor.execute('UPDATE persons SET consent_given=1 WHERE id=%s', (person_id,))
            self.login()
            deleted = self.client.delete(f'/api/persons/{person_id}/face', headers=self.headers())
            self.assertEqual(deleted.status_code, 200)
            self.assertIsNotNone(self.client.get(f'/api/persons/{person_id}').json)
            self.assertEqual(self.client.get('/api/face/status').json['enrolled_count'], 0)
            self.assertEqual(self.face_upload(f'/api/persons/{person_id}/face').status_code, 201)
            self.client.delete(f'/api/persons/{person_id}', headers=self.headers())
            self.assertEqual(self.client.get('/api/face/status').json['enrolled_count'], 0)

    def test_face_unknown_ambiguous_and_malformed_template(self):
        self.login()
        ids = [self.register(name=f'가상 인물 {index}').json['id'] for index in range(2)]
        vector = np.zeros(512, dtype=np.float32)
        vector[0] = 1
        engine = self.app.extensions['face_engine']
        with patch.object(engine, 'extract_with_landmarks', return_value=(vector, None)):
            self.assertEqual(self.face_upload('/api/face/recognize').json['status'], 'empty_gallery')
            for person_id in ids:
                self.assertEqual(self.face_upload(f'/api/persons/{person_id}/face').status_code, 201)
            ambiguous = self.face_upload('/api/face/recognize').json
            self.assertEqual(ambiguous['status'], 'ambiguous')
            self.assertIsNone(ambiguous['person'])
        other = np.roll(vector, 1)
        with patch.object(engine, 'extract_with_landmarks', return_value=(other, None)):
            unknown = self.face_upload('/api/face/recognize').json
            self.assertEqual(unknown['status'], 'unknown')
            self.assertIsNone(unknown['person'])
        with self.admin.cursor() as cursor:
            cursor.execute('UPDATE person_face_templates SET embedding_cipher=%s WHERE person_id=%s', (b'corrupt', ids[0]))
        with patch.object(engine, 'extract_with_landmarks', return_value=(vector, None)):
            self.assertEqual(self.face_upload('/api/face/recognize').status_code, 503)

    def test_face_input_validation_and_real_inference(self):
        self.assertEqual(self.client.get('/api/face/status').status_code, 401)
        self.login()
        self.assertEqual(self.client.post('/api/face/recognize', json={}, headers=self.headers()).status_code, 400)
        self.assertEqual(self.face_upload('/api/face/recognize', b'not-an-image').status_code, 400)
        blank = BytesIO()
        Image.new('RGB', (640, 480), 'white').save(blank, format='JPEG')
        response = self.face_upload('/api/face/recognize', blank.getvalue())
        self.assertEqual(response.status_code, 400, response.json)
        self.assertEqual(response.json['code'], 'no_face')
        self.assertNotIn('face_geometry', response.json)

        # 공개 예제 사진으로 실제 추론과 DB 연결을 검증한다. 회전 정보도 적용해야 한다.
        from skimage.data import astronaut
        image = Image.fromarray(astronaut())
        enrollment = BytesIO()
        image.save(enrollment, format='JPEG', quality=95)
        query = BytesIO()
        query_image = Image.new('RGB', (768, 512))
        query_image.paste(ImageEnhance.Brightness(image).enhance(0.9))
        orientation = Image.Exif()
        orientation[274] = 6
        query_image.transpose(Image.Transpose.ROTATE_90).save(
            query, format='JPEG', quality=85, exif=orientation,
        )
        person_id = self.register(name='공개 예제 테스트').json['id']
        saved = self.face_upload(f'/api/persons/{person_id}/face', enrollment.getvalue())
        self.assertEqual(saved.status_code, 201, saved.json)
        response = self.face_upload('/api/face/recognize', query.getvalue())
        self.assertEqual(response.status_code, 200, response.json)
        self.assertTrue(response.json['matched'], response.json)
        self.assertEqual(response.json['person']['id'], person_id)
        self.assertGreater(response.json['similarity'], 0.5)
        geometry = response.json['face_geometry']
        self.assertEqual((geometry['width'], geometry['height']), query_image.size)
        self.assertEqual(len(geometry['points']), 5)
        left, top, right, bottom = geometry['box']
        self.assertTrue(0 <= left < right <= geometry['width'])
        self.assertTrue(0 <= top < bottom <= geometry['height'])
        for x, y in geometry['points']:
            self.assertTrue(left <= x <= right and top <= y <= bottom)
        self.assertNotIn('embedding', json.dumps(response.json))


class FaceVectorTests(unittest.TestCase):
    def test_unknown_and_ambiguous_are_not_confirmed(self):
        vector = np.eye(1, 512, dtype=np.float32)[0]
        self.assertEqual(choose_match(vector, [], .5, .05)[2], 'empty_gallery')
        self.assertEqual(choose_match(vector, [(1, np.roll(vector, 1))], .5, .05)[2], 'unknown')
        self.assertEqual(choose_match(vector, [(1, vector), (2, vector)], .5, .05)[2], 'ambiguous')
        self.assertEqual(choose_match(vector, [(1, vector)], .5, .05)[0], 1)

    def test_invalid_images_and_vectors(self):
        with self.assertRaises(FaceError):
            decode_image(b'not an image')
        for invalid in (np.zeros(512), np.ones(511), np.full(512, np.nan)):
            with self.assertRaises(FaceError):
                normalize(invalid)


if __name__ == '__main__':
    unittest.main(verbosity=2)
