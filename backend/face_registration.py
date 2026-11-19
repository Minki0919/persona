"""웹과 로컬 관리 명령에서 공유하는 얼굴 특징 등록."""

import api_queries as sql
from db import transaction
from face_engine import MODEL_ID


FACE_NOTICE = '2026-11-face-v1'


def find_enrollment_person(person_id):
    """인물 정보 조회에 동의한 등록 대상의 정보를 찾는다."""
    with transaction() as cursor:
        cursor.execute(sql.PERSON, (person_id,))
        return cursor.fetchone()


def store_face_template(person_id, vector, cipher):
    """암호화한 특징을 등록하거나 같은 인물의 기존 특징을 교체한다."""
    encrypted = cipher.encrypt(vector.astype('<f4').tobytes())
    with transaction() as cursor:
        # 특징을 추출하는 도중 동의 상태가 바뀌거나 인물이 삭제됐는지 확인한다.
        cursor.execute(sql.LOCK_CONSENTING_PERSON, (person_id,))
        if not cursor.fetchone():
            return False
        cursor.execute(sql.UPSERT_FACE_TEMPLATE, (person_id, MODEL_ID, encrypted, FACE_NOTICE))
    return True
