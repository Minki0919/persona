"""로컬 관리자용 계정·암호화 키·얼굴 등록 명령."""

import argparse
import getpass
from pathlib import Path

from dotenv import load_dotenv
import pymysql
from werkzeug.security import generate_password_hash

from db import transaction
from security import initialize_face_key, initialize_secrets
from routes.accounts import USERNAME, recovery_email

load_dotenv(Path(__file__).with_name('.env'))


def enroll_face_from_file(person_id, photo_path, parser):
    """웹 서버 없이 사진을 읽고 지정한 인물에 특징을 연결한다."""
    from cryptography.fernet import Fernet

    from face_engine import FaceEngine, FaceError, MAX_IMAGE_BYTES
    from face_registration import find_enrollment_person, store_face_template
    from security import load_face_key

    if person_id < 1:
        parser.error('인물 ID는 1 이상의 숫자로 입력하세요.')
    try:
        person = find_enrollment_person(person_id)
        if person is None:
            parser.error('해당 ID에 정보 등록에 동의한 인물이 없습니다.')
        print(f"등록 대상은 {person['name']} 님입니다. (ID {person['id']})")
        print('등록된 얼굴 특징이 있으면 이번 사진에서 추출한 특징으로 교체합니다.')
        if input('참가자가 얼굴 특징 저장과 조회에 동의했고 등록할까요? (y/N) ').strip().lower() != 'y':
            print('얼굴 등록을 취소했습니다.')
            return

        with photo_path.open('rb') as photo:
            content = photo.read(MAX_IMAGE_BYTES + 1)
        vector, _ = FaceEngine().extract_with_landmarks(content)
        if not store_face_template(person_id, vector, Fernet(load_face_key())):
            parser.error('인물 정보나 동의 상태가 바뀌었습니다. ID를 다시 확인하세요.')
    except OSError:
        parser.error('사진 파일을 읽을 수 없습니다. 경로와 파일 접근 권한을 확인하세요.')
    except (FaceError, RuntimeError) as error:
        parser.error(str(error))
    except pymysql.MySQLError as error:
        parser.error(f'DB 연결 또는 처리에 실패했습니다. 오류 코드 {error.args[0]}')
    except EOFError:
        parser.error('터미널에서 등록 대상을 직접 확인한 뒤 실행하세요.')
    print(f'인물 ID {person_id}의 얼굴 특징을 저장했습니다.')


def main():
    parser = argparse.ArgumentParser(description='PERSONA 로컬 관리')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('init-secrets')
    sub.add_parser('init-face-key')
    face = sub.add_parser('enroll-face', help='사진 파일을 인물 ID에 연결')
    face.add_argument('person_id', type=int, help='persons 테이블의 id')
    face.add_argument('photo_path', type=Path, help='JPG, PNG 또는 WebP 파일 경로')
    user = sub.add_parser('create-user')
    user.add_argument('username')
    user.add_argument('--role', choices=['admin', 'viewer'], default='viewer')
    reset = sub.add_parser('reset-password')
    reset.add_argument('username')
    recovery = sub.add_parser('set-recovery-email')
    recovery.add_argument('username')
    args = parser.parse_args()

    if args.command == 'init-face-key':
        initialize_face_key()
        print('얼굴 특징 암호화 키를 준비했습니다. 기존 키는 유지했습니다.')
        return
    if args.command == 'init-secrets':
        initialize_secrets()
        print('로컬 세션 키를 준비했습니다. 기존 파일은 변경하지 않았습니다.')
        return
    if args.command == 'enroll-face':
        enroll_face_from_file(args.person_id, args.photo_path, parser)
        return
    if not USERNAME.fullmatch(args.username):
        parser.error('아이디는 영문·숫자·밑줄·점·하이픈 3~64자입니다.')
    if args.command == 'set-recovery-email':
        # 주소가 바뀌면 이전 주소로 보낸 재설정 링크를 만료시킨다.
        try:
            email = recovery_email(input('복구 이메일: '))
            with transaction() as cursor:
                cursor.execute('SELECT id FROM user_accounts WHERE username=%s FOR UPDATE', (args.username,))
                account = cursor.fetchone()
                if not account:
                    parser.error('계정을 찾지 못했습니다.')
                cursor.execute('SELECT user_id FROM account_settings WHERE user_id=%s FOR UPDATE',
                               (account['id'],))
                if cursor.fetchone():
                    cursor.execute('UPDATE account_settings SET recovery_email=%s, reset_token_hash=NULL, '
                                   'reset_expires_at=NULL WHERE user_id=%s', (email, account['id']))
                else:
                    cursor.execute('INSERT INTO account_settings(user_id,recovery_email) VALUES (%s,%s)',
                                   (account['id'], email))
        except ValueError as error:
            parser.error(str(error))
        except pymysql.IntegrityError:
            parser.error('다른 계정에 등록된 이메일입니다.')
        except pymysql.MySQLError as error:
            parser.error(f'DB 처리에 실패했습니다. 오류 코드: {error.args[0]}')
        print('복구 이메일을 설정했습니다.')
        return
    password = getpass.getpass('새 비밀번호 (12자 이상): ')
    if not 12 <= len(password) <= 256 or password != getpass.getpass('비밀번호 확인: '):
        parser.error('비밀번호 길이 또는 확인 입력을 점검하세요.')
    hashed = generate_password_hash(password)

    try:
        with transaction() as cursor:
            if args.command == 'create-user':
                cursor.execute(
                    'INSERT INTO user_accounts (username, password_hash, access_role) VALUES (%s, %s, %s)',
                    (args.username, hashed, args.role),
                )
            else:
                cursor.execute('SELECT id FROM user_accounts WHERE username = %s FOR UPDATE', (args.username,))
                row = cursor.fetchone()
                if row is None:
                    parser.error('계정을 찾지 못했습니다.')
                cursor.execute('UPDATE user_accounts SET password_hash = %s WHERE id = %s', (hashed, row['id']))
                cursor.execute('DELETE FROM auth_sessions WHERE user_id = %s', (row['id'],))
                cursor.execute('UPDATE account_settings SET reset_token_hash=NULL, reset_expires_at=NULL '
                               'WHERE user_id=%s', (row['id'],))
    except pymysql.IntegrityError:
        parser.error('이미 존재하는 아이디입니다.')
    except pymysql.MySQLError as error:
        parser.error(f'DB 연결 또는 처리에 실패했습니다. 오류 코드: {error.args[0]}')
    print('계정 처리를 완료했습니다.')


if __name__ == '__main__':
    main()
