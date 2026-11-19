"""프로젝트 바깥에 세션 서명 키와 얼굴 특징 암호화 키를 보관한다."""

import json
import os
from pathlib import Path
import secrets

from cryptography.fernet import Fernet


def secrets_path():
    explicit_path = os.environ.get('FACE_WEB_SECRETS_FILE')
    if explicit_path:
        return Path(explicit_path).expanduser()
    local_data = os.environ.get('LOCALAPPDATA')
    if not local_data:
        raise RuntimeError('FACE_WEB_SECRETS_FILE 경로를 설정하세요.')
    return Path(local_data) / 'face-web-tools' / 'backend-secrets.json'


def initialize_secrets():
    """세션 키가 없을 때만 만들고, 기존 파일은 그대로 쓴다."""
    path = secrets_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open('x', encoding='utf-8') as file:
            json.dump({'session_secret': secrets.token_hex(32)}, file)
    except FileExistsError:
        pass
    return path


def load_session_secret():
    path = secrets_path()
    if not path.exists():
        raise RuntimeError('먼저 python manage.py init-secrets를 실행하세요.')
    try:
        values = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise RuntimeError('로컬 세션 키 파일을 읽을 수 없습니다.') from error
    secret = values.get('session_secret') if isinstance(values, dict) else None
    if not isinstance(secret, str) or len(secret) < 32:
        raise RuntimeError('로컬 세션 키 형식을 확인하세요.')
    return secret


def face_key_path():
    return secrets_path().with_name('face-template.key')


def initialize_face_key():
    """얼굴 특징 암호화에는 세션 서명과 다른 키를 쓴다."""
    path = face_key_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open('xb') as output:
            output.write(Fernet.generate_key())
    except FileExistsError:
        pass
    load_face_key()
    return path


def load_face_key():
    # 키가 없거나 형식이 틀리면 새 키를 생성하지 않고 설정 오류를 알려준다.
    try:
        key = face_key_path().read_bytes().strip()
        Fernet(key)
    except (OSError, ValueError) as error:
        raise RuntimeError('얼굴 암호화 키가 없습니다. python manage.py init-face-key를 실행하세요.') from error
    return key
