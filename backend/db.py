"""MySQL 작업이 성공하면 커밋하고 예외가 나면 롤백한다."""

import os
from contextlib import contextmanager

from flask import current_app, has_app_context
import pymysql


@contextmanager
def transaction():
    # Flask는 앱 설정, 독립 실행 관리 명령은 환경변수에서 접속 값을 읽는다.
    settings = current_app.config if has_app_context() else os.environ
    connection = pymysql.connect(
        host=settings.get('MYSQL_HOST', '127.0.0.1'),
        port=int(settings.get('MYSQL_PORT', '3306')),
        user=settings.get('MYSQL_USER', 'face_app'),
        password=settings.get('MYSQL_PASSWORD', ''),
        database=settings.get('MYSQL_DATABASE', 'face_web'),
        charset='utf8mb4',
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=5,
        autocommit=False,
    )
    try:
        with connection.cursor() as cursor:
            yield cursor
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
