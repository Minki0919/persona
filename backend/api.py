"""Flask 앱을 구성하고 세션 인증, CSRF 검사, 공통 오류 응답을 등록한다."""

from collections import OrderedDict, deque
from datetime import timedelta
from functools import wraps
import hashlib
import hmac
import os
from pathlib import Path
import secrets
import threading
import time

from dotenv import load_dotenv
from flask import Flask, g, jsonify, request, session
import pymysql
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

import api_queries as sql
from db import transaction
from security import load_session_secret
from routes.accounts import PLEDGE_VERSION, public_account, register_account_routes
from routes.faces import register_face_routes
from routes.people import register_person_routes

load_dotenv(Path(__file__).with_name('.env'))


def token_hash(token):
    """DB 조회에는 쿠키에 담긴 세션 토큰의 해시를 사용한다."""
    return hashlib.sha256(token.encode()).hexdigest()


def create_app(config=None):
    """테스트에서는 별도 DB와 키를 넘겨 같은 라우트를 검증할 수 있다."""
    app = Flask(__name__)
    app.config.update(
        MAX_CONTENT_LENGTH=6 * 1024 * 1024,
        FACE_MATCH_THRESHOLD=os.getenv('FACE_MATCH_THRESHOLD', '0.5'),
        FACE_MATCH_MARGIN=os.getenv('FACE_MATCH_MARGIN', '0.05'),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=os.getenv('COOKIE_SECURE') == 'true',
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=60),
        SESSION_REFRESH_EACH_REQUEST=False,
        NOTICE_VERSION='2026-11-person-v1',
        PUBLIC_APP_URL=os.getenv('PUBLIC_APP_URL', 'http://127.0.0.1:5173'),
        RECOVERY_MAIL_MODE=os.getenv('RECOVERY_MAIL_MODE', 'smtp'),
        SMTP_HOST=os.getenv('SMTP_HOST', ''),
        SMTP_PORT=os.getenv('SMTP_PORT', '587'),
        SMTP_FROM=os.getenv('SMTP_FROM', ''),
        SMTP_USERNAME=os.getenv('SMTP_USERNAME', ''),
        SMTP_PASSWORD=os.getenv('SMTP_PASSWORD', ''),
        SMTP_SECURITY=os.getenv('SMTP_SECURITY', 'starttls'),
        MYSQL_HOST=os.getenv('MYSQL_HOST', '127.0.0.1'),
        MYSQL_PORT=os.getenv('MYSQL_PORT', '3306'),
        MYSQL_USER=os.getenv('MYSQL_USER', 'face_app'),
        MYSQL_PASSWORD=os.getenv('MYSQL_PASSWORD', ''),
        MYSQL_DATABASE=os.getenv('MYSQL_DATABASE', 'face_web'),
    )
    if not config or not config.get('SECRET_KEY'):
        app.config['SECRET_KEY'] = load_session_secret()
    app.config.update(config or {})
    attempts = OrderedDict()
    attempt_lock = threading.Lock()
    dummy_hash = generate_password_hash(secrets.token_urlsafe(24))

    def require_login(admin=False, *, pledge=True):
        """매 요청마다 DB 세션, 서약 버전, 관리자 권한을 확인한다."""
        def decorate(fn):
            @wraps(fn)
            def wrapped(*args, **kwargs):
                sid = session.get('sid')
                if not isinstance(sid, str):
                    return jsonify(error='로그인이 필요합니다.'), 401
                with transaction() as cursor:
                    cursor.execute(sql.SESSION, (token_hash(sid),))
                    user = cursor.fetchone()
                if user is None:
                    session.clear()
                    return jsonify(error='로그인이 만료되었습니다.'), 401
                user = public_account(user)
                if pledge and not user['pledge_accepted']:
                    return jsonify(error='먼저 이용 서약을 확인하세요.', code='pledge_required'), 403
                if admin and user['access_role'] != 'admin':
                    return jsonify(error='관리자 권한이 필요합니다.'), 403
                g.user = user
                return fn(*args, **kwargs)
            return wrapped
        return decorate

    @app.before_request
    def protect_writes():
        # 사진 요청만 multipart 크기를 허용하고, 데이터 변경 요청에는 CSRF 검사를 적용한다.
        if not (request.path == '/api/face/recognize' or
                (request.path.startswith('/api/persons/') and request.path.endswith('/face'))):
            request.max_content_length = 16 * 1024
        if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            expected = session.get('csrf')
            actual = request.headers.get('X-CSRF-Token')
            if (not isinstance(expected, str) or not isinstance(actual, str)
                    or not hmac.compare_digest(expected.encode(), actual.encode())):
                return jsonify(error='CSRF 토큰을 확인하세요.', code='csrf_invalid'), 403

    @app.after_request
    def headers(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        return response

    @app.errorhandler(ValueError)
    def invalid(error):
        return jsonify(error=str(error)), 400

    @app.errorhandler(pymysql.MySQLError)
    def database_error(error):
        app.logger.warning('MySQL error code: %s', error.args[0])
        return jsonify(error='DB 처리에 실패했습니다. 서버 설정을 확인하세요.'), 503

    @app.errorhandler(HTTPException)
    def http_error(error):
        messages = {
            413: '요청 크기가 너무 큽니다. 얼굴 사진은 5MB 이하, 일반 정보는 16KB 이하로 전달하세요.',
            404: 'API 경로를 확인하세요.',
            405: '허용되지 않은 메서드입니다.',
        }
        return jsonify(error=messages.get(error.code, '요청 형식을 확인하세요.')), error.code

    @app.get('/api/auth/csrf')
    def csrf():
        if 'csrf' not in session:
            session['csrf'] = secrets.token_urlsafe(32)
        return jsonify(csrf_token=session['csrf'], notice_version=app.config['NOTICE_VERSION'],
                       pledge_version=PLEDGE_VERSION)

    @app.post('/api/auth/login')
    def login():
        data = json_body()
        username = data.get('username', '')
        password = data.get('password', '')
        if (not isinstance(username, str) or not 1 <= len(username) <= 64
                or not isinstance(password, str) or not 1 <= len(password) <= 256):
            raise ValueError('아이디와 비밀번호를 확인하세요.')
        ip = request.remote_addr or 'local'
        now = time.monotonic()
        with attempt_lock:
            history = attempts.setdefault(ip, deque())
            while history and history[0] < now - 300:
                history.popleft()
            if len(history) >= 10:
                response = jsonify(error='로그인 시도가 많습니다. 잠시 후 다시 시도하세요.')
                response.headers['Retry-After'] = '300'
                return response, 429
            history.append(now)
            attempts.move_to_end(ip)
            if len(attempts) > 2048:
                attempts.popitem(last=False)
        with transaction() as cursor:
            cursor.execute(sql.ACCOUNT, (username,))
            user = cursor.fetchone()
        # 계정이 없는 경우에도 해시 검증을 수행해 응답 시간 차이를 줄인다.
        valid = check_password_hash(user['password_hash'] if user else dummy_hash, password)
        if not valid or not user or not user['is_active']:
            return jsonify(error='아이디 또는 비밀번호가 올바르지 않습니다.'), 401
        sid = secrets.token_urlsafe(32)
        with transaction() as cursor:
            # 비밀번호가 검증 도중 바뀌었으면 이전 비밀번호로 세션을 만들지 않는다.
            cursor.execute(sql.LOCK_ACCOUNT_FOR_LOGIN, (user['id'],))
            current = cursor.fetchone()
            if not current or not current['is_active'] or current['password_hash'] != user['password_hash']:
                return jsonify(error='아이디 또는 비밀번호가 올바르지 않습니다.'), 401
            if session.get('sid'):
                cursor.execute(sql.DELETE_SESSION, (token_hash(session['sid']),))
            cursor.execute(sql.DELETE_EXPIRED_SESSIONS)
            cursor.execute(sql.INSERT_SESSION, (token_hash(sid), user['id']))
        session.clear()
        session.permanent = True
        session.update(sid=sid, csrf=secrets.token_urlsafe(32))
        return jsonify(
            user=public_account(user),
            csrf_token=session['csrf'],
        )

    @app.get('/api/auth/me')
    @require_login(pledge=False)
    def me():
        return jsonify(user=g.user)

    @app.post('/api/auth/logout')
    @require_login(pledge=False)
    def logout():
        with transaction() as cursor:
            cursor.execute(sql.DELETE_SESSION, (token_hash(session['sid']),))
        session.clear()
        return jsonify(message='로그아웃되었습니다.')

    @app.get('/api/health')
    def health():
        with transaction() as cursor:
            cursor.execute('SELECT 1')
        return jsonify(status='ok', database='mysql', sql_mode='direct')

    register_account_routes(app, require_login, json_body)
    register_face_routes(app, require_login)
    register_person_routes(app, require_login, json_body)
    return app


def json_body():
    """등록과 로그인 요청에서 JSON 객체만 받는다."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError('JSON 객체를 전달하세요.')
    return data
