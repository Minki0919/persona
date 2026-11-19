"""조회 계정 가입, 이용 서약, 일회용 비밀번호 재설정 링크를 처리한다."""

from collections import OrderedDict, deque
from email.message import EmailMessage
import hashlib
from ipaddress import ip_address
import os
from pathlib import Path
import re
import secrets
import smtplib
import ssl
from threading import Lock
import time
from urllib.parse import urlencode, urlsplit

from flask import g, jsonify, request
import pymysql
from werkzeug.security import generate_password_hash

from db import transaction


PLEDGE_VERSION = '2026-11-workspace-v1'
TOKEN_LIFETIME_MINUTES = 20
USERNAME = re.compile(r'[A-Za-z0-9_.-]{3,64}')
EMAIL = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
RESET_TOKEN = re.compile(r'[A-Za-z0-9_-]{43}')
RESET_INVALID = '재설정 링크가 만료되었거나 이미 사용됐습니다. 새 링크를 요청하세요.'


def public_account(user):
    """화면에 필요한 계정·권한·서약 정보만 반환한다."""
    return {
        'id': user['id'], 'username': user['username'], 'access_role': user['access_role'],
        'pledge_version': PLEDGE_VERSION,
        'pledge_accepted': user.get('accepted_version') == PLEDGE_VERSION,
    }


def recovery_email(value):
    email = value.strip().lower() if isinstance(value, str) else ''
    if len(email) > 254 or not EMAIL.fullmatch(email) or '..' in email:
        raise ValueError('올바른 복구 이메일 주소를 입력하세요.')
    return email


def new_password(value):
    if not isinstance(value, str) or not 12 <= len(value) <= 256:
        raise ValueError('비밀번호는 12~256자로 입력하세요.')
    return value


def reset_url(config, token):
    # 주소는 서버 설정에서 가져오며 링크 토큰은 프래그먼트에 넣는다.
    base = config['PUBLIC_APP_URL'].rstrip('/')
    parts = urlsplit(base)
    local = parts.hostname in ('localhost', '127.0.0.1', '::1')
    if not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
        raise RuntimeError('Invalid PUBLIC_APP_URL')
    if parts.scheme != 'https' and not (parts.scheme == 'http' and local):
        raise RuntimeError('PUBLIC_APP_URL requires HTTPS or localhost')
    return base + '/#reset-password?' + urlencode({'token': token})


def delivery_mode(config):
    mode = config['RECOVERY_MAIL_MODE']
    if mode == 'local':
        if (urlsplit(config['PUBLIC_APP_URL']).hostname in ('localhost', '127.0.0.1', '::1')
                and ip_address(request.remote_addr or '::').is_loopback):
            return mode
    elif (mode == 'smtp' and config['SMTP_HOST'] and config['SMTP_FROM']
          and config['SMTP_SECURITY'] in ('ssl', 'starttls')):
        return mode
    return None


def send_reset(config, email, token, mode):
    message = EmailMessage()
    message['From'] = config['SMTP_FROM'] or 'PERSONA <no-reply@localhost>'
    message['To'] = email
    message['Subject'] = 'PERSONA 비밀번호 재설정'
    message.set_content(
        '아래 링크에서 새 비밀번호를 설정하세요. 링크는 20분 동안 한 번 사용할 수 있습니다.\n\n'
        + reset_url(config, token) + '\n\n본인이 요청하지 않았다면 이 메일을 무시하세요.'
    )
    if mode == 'local':
        # 로컬 실습 메일은 웹에서 접근할 수 없는 사용자 폴더에 저장한다.
        folder = Path(config.get('RECOVERY_MAILBOX') or (Path.home() / '.face-web-tools' / 'recovery-mail'))
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        for old_message in folder.glob('reset-*.eml'):
            try:
                if time.time() - old_message.stat().st_mtime > TOKEN_LIFETIME_MINUTES * 60:
                    old_message.unlink(missing_ok=True)
            except FileNotFoundError:
                pass
        path = folder / ('reset-' + time.strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(6) + '.eml')
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as output:
            output.write(message.as_bytes())
        return
    context = ssl.create_default_context()
    host, port = config['SMTP_HOST'], int(config['SMTP_PORT'])
    if config['SMTP_SECURITY'] == 'ssl':
        connection = smtplib.SMTP_SSL(host, port, timeout=8, context=context)
    else:
        connection = smtplib.SMTP(host, port, timeout=8)
    with connection:
        if config['SMTP_SECURITY'] == 'starttls':
            connection.starttls(context=context)
        if config['SMTP_USERNAME']:
            connection.login(config['SMTP_USERNAME'], config['SMTP_PASSWORD'])
        connection.send_message(message)


def register_account_routes(app, require_login, json_body):
    histories = OrderedDict()
    lock = Lock()

    def limited(action, maximum):
        """기능과 IP별로 최근 5분간 요청 수를 제한한다."""
        now = time.monotonic()
        ip = request.remote_addr or 'local'
        with lock:
            key = (action, ip)
            events = histories.setdefault(key, deque())
            histories.move_to_end(key)
            while events and events[0] <= now - 300:
                events.popleft()
            if len(events) >= maximum:
                response = jsonify(error='요청이 많습니다. 잠시 후 다시 시도하세요.')
                response.headers['Retry-After'] = '300'
                return response, 429
            events.append(now)
            if len(histories) > 2048:
                histories.popitem(last=False)
        return None

    @app.post('/api/auth/signup')
    def signup():
        denied = limited('signup', 8)
        if denied:
            return denied
        body = json_body()
        name = body.get('username')
        if not isinstance(name, str) or not USERNAME.fullmatch(name):
            raise ValueError('아이디는 영문·숫자·밑줄·점·하이픈 3~64자로 입력하세요.')
        email = recovery_email(body.get('email'))
        password_hash = generate_password_hash(new_password(body.get('password')))
        try:
            with transaction() as cursor:
                cursor.execute("INSERT INTO user_accounts(username,password_hash,access_role) "
                               "VALUES (%s,%s,'viewer')", (name, password_hash))
                cursor.execute('INSERT INTO account_settings(user_id,recovery_email) VALUES (%s,%s)',
                               (cursor.lastrowid, email))
        except pymysql.IntegrityError as error:
            if error.args[0] != 1062:
                raise
            return jsonify(error='가입할 수 없는 아이디 또는 이메일입니다.'), 409
        return jsonify(message='조회 계정을 만들었습니다.'), 201

    @app.post('/api/auth/pledge')
    @require_login(pledge=False)
    def accept_pledge():
        body = json_body()
        if body.get('accepted') is not True or body.get('pledge_version') != PLEDGE_VERSION:
            raise ValueError('현재 이용 서약을 읽고 동의해 주세요.')
        with transaction() as cursor:
            cursor.execute(
                'INSERT INTO account_settings(user_id,pledge_version,pledged_at) VALUES (%s,%s,UTC_TIMESTAMP()) '
                'ON DUPLICATE KEY UPDATE pledged_at=IF(pledge_version <=> %s, pledged_at, UTC_TIMESTAMP()), '
                'pledge_version=%s', (g.user['id'], PLEDGE_VERSION, PLEDGE_VERSION, PLEDGE_VERSION),
            )
        return jsonify(user={**g.user, 'pledge_accepted': True})

    @app.post('/api/auth/password/forgot')
    def forgot():
        denied = limited('forgot', 8)
        if denied:
            return denied
        email = recovery_email(json_body().get('email'))
        mode = delivery_mode(app.config)
        if not mode:
            return jsonify(error='복구 메일 설정이 필요합니다. 관리자에게 문의하세요.',
                           code='recovery_unavailable'), 503
        token = secrets.token_urlsafe(32)
        digest = hashlib.sha256(token.encode('ascii')).hexdigest()
        # 메일 전송이 실패하면 롤백해 기존 재설정 링크를 유지한다.
        try:
            with transaction() as cursor:
                cursor.execute(
                    'SELECT a.user_id FROM account_settings a JOIN user_accounts u ON u.id = a.user_id '
                    'WHERE a.recovery_email=%s AND u.is_active=1 FOR UPDATE', (email,),
                )
                row = cursor.fetchone()
                if row:
                    cursor.execute(
                        'UPDATE account_settings SET reset_token_hash=%s, '
                        'reset_expires_at=DATE_ADD(UTC_TIMESTAMP(),INTERVAL %s MINUTE) WHERE user_id=%s',
                        (digest, TOKEN_LIFETIME_MINUTES, row['user_id']),
                    )
                    send_reset(app.config, email, token, mode)
        except (OSError, smtplib.SMTPException, RuntimeError, ValueError) as error:
            # 응답 내용으로 이메일 등록 여부를 구분할 수 없게 한다.
            app.logger.error('Password recovery delivery failed (%s)', type(error).__name__)
        message = ('입력한 이메일에 연결된 계정이 있으면 이 PC의 개발용 메일함에 재설정 메일을 저장합니다.'
                   if mode == 'local' else '입력한 이메일에 연결된 계정이 있으면 재설정 메일을 보냅니다.')
        return jsonify(message=message, delivery=mode), 202

    @app.post('/api/auth/password/reset')
    def reset():
        denied = limited('reset', 12)
        if denied:
            return denied
        body = json_body()
        token = body.get('token')
        password = new_password(body.get('password'))
        if not isinstance(token, str) or not RESET_TOKEN.fullmatch(token):
            raise ValueError(RESET_INVALID)
        digest = hashlib.sha256(token.encode('ascii')).hexdigest()
        with transaction() as cursor:
            cursor.execute(
                'SELECT a.user_id FROM account_settings a JOIN user_accounts u ON u.id=a.user_id '
                'WHERE a.reset_token_hash=%s AND a.reset_expires_at>UTC_TIMESTAMP() AND u.is_active=1 '
                'FOR UPDATE', (digest,),
            )
            row = cursor.fetchone()
            if not row:
                raise ValueError(RESET_INVALID)
            cursor.execute('UPDATE user_accounts SET password_hash=%s WHERE id=%s',
                           (generate_password_hash(password), row['user_id']))
            cursor.execute('UPDATE account_settings SET reset_token_hash=NULL, reset_expires_at=NULL '
                           'WHERE user_id=%s', (row['user_id'],))
            # 링크를 한 번만 쓸 수 있게 하고, 이전 비밀번호로 만든 세션도 무효화한다.
            cursor.execute('DELETE FROM auth_sessions WHERE user_id=%s', (row['user_id'],))
        return jsonify(message='새 비밀번호를 저장했습니다.')
