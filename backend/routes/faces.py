"""별도 동의를 확인해 얼굴 특징을 등록하고, 유사도 비교로 인물 정보를 조회한다."""

import time

from cryptography.fernet import Fernet, InvalidToken
from flask import jsonify, request
import numpy as np

import api_queries as sql
from db import transaction
from face_engine import DIMENSIONS, FaceEngine, FaceError, MAX_IMAGE_BYTES, MODEL_ID, choose_match, normalize
from face_registration import FACE_NOTICE, find_enrollment_person, store_face_template
from security import load_face_key


def register_face_routes(app, require_login):
    engine = app.config.get('FACE_ENGINE') or FaceEngine()
    app.extensions['face_engine'] = engine
    threshold = float(app.config.get('FACE_MATCH_THRESHOLD', 0.5))
    margin = float(app.config.get('FACE_MATCH_MARGIN', 0.05))
    if not 0 < threshold < 1 or not 0 <= margin < 1:
        raise RuntimeError('얼굴 일치 기준 설정을 확인하세요.')

    def cipher():
        try:
            key = app.config.get('FACE_ENCRYPTION_KEY') or load_face_key()
            return Fernet(key.encode() if isinstance(key, str) else key)
        except (RuntimeError, ValueError) as error:
            raise FaceError('얼굴 특징 암호화 키를 확인하세요. manage.py init-face-key를 실행하세요.',
                            'key_unavailable', 503) from error

    def photo():
        """multipart 이미지 한 장만 읽고 초과 용량은 모델 입력 검증에 전달한다."""
        if set(request.files) != {'image'} or len(request.files.getlist('image')) != 1:
            raise FaceError('image 항목으로 얼굴 사진 한 장을 전달하세요.')
        return request.files['image'].read(MAX_IMAGE_BYTES + 1)

    @app.errorhandler(FaceError)
    def face_error(error):
        return jsonify(error=str(error), code=error.code), error.status

    @app.get('/api/face/status')
    @require_login()
    def face_status():
        with transaction() as cursor:
            cursor.execute(sql.COUNT_FACE_TEMPLATES, (MODEL_ID,))
            total = cursor.fetchone()['total']
        return jsonify(model='buffalo_l', model_ready=engine.ready(), enrolled_count=total,
                       face_notice_version=FACE_NOTICE, threshold=threshold, margin=margin,
                       provider='CPUExecutionProvider', liveness=False)

    @app.post('/api/persons/<int:person_id>/face')
    @require_login(admin=True)
    def enroll_face(person_id):
        if request.form.get('consent') != 'true' or request.form.get('notice_version') != FACE_NOTICE:
            raise FaceError('얼굴 특징의 저장·검색에 대한 참가자 동의를 확인하세요.')
        if not find_enrollment_person(person_id):
            return jsonify(error='조회 가능한 인물이 없습니다.'), 404
        vector, _ = engine.extract_with_landmarks(photo())
        if not store_face_template(person_id, vector, cipher()):
            return jsonify(error='조회 가능한 인물이 없습니다.'), 404
        return jsonify(message='얼굴 특징을 저장했습니다. 원본 사진은 보관하지 않습니다.', person_id=person_id), 201

    @app.delete('/api/persons/<int:person_id>/face')
    @require_login(admin=True)
    def remove_face(person_id):
        with transaction() as cursor:
            cursor.execute(sql.LOCK_CONSENTING_PERSON, (person_id,))
            if not cursor.fetchone():
                return jsonify(error='조회 가능한 인물이 없습니다.'), 404
            cursor.execute(sql.DELETE_FACE_TEMPLATE, (person_id,))
        return jsonify(message='등록된 얼굴 특징을 삭제했습니다.')

    @app.post('/api/face/recognize')
    @require_login()
    def recognize():
        started = time.perf_counter()
        vector, geometry = engine.extract_with_landmarks(photo())
        with transaction() as cursor:
            cursor.execute(sql.FACE_CANDIDATES, (MODEL_ID,))
            rows = cursor.fetchall()
        decryptor = cipher()
        candidates = []
        for row in rows:
            try:
                raw = decryptor.decrypt(bytes(row['embedding_cipher']))
                if len(raw) != DIMENSIONS * 4:
                    raise ValueError('Unexpected embedding size')
                candidates.append((row['person_id'], normalize(np.frombuffer(raw, dtype='<f4'))))
            except (InvalidToken, ValueError, FaceError) as error:
                # 암호화 키나 데이터에 문제가 있으면 일부 후보로 조회를 계속하지 않는다.
                raise FaceError('저장된 얼굴 특징을 읽지 못했습니다. 관리자에게 키 설정을 확인해 달라고 요청하세요.',
                                'template_unavailable', 503) from error
        person_id, score, status = choose_match(vector, candidates, threshold, margin)
        person = None
        if person_id is not None:
            # 비교 직후 얼굴이 삭제·교체되거나 동의가 철회됐는지 다시 확인한다.
            with transaction() as cursor:
                encrypted = next(row['embedding_cipher'] for row in rows if row['person_id'] == person_id)
                cursor.execute(sql.MATCHED_PERSON, (person_id, MODEL_ID, encrypted))
                person = cursor.fetchone()
            if person is None:
                status = 'unknown'
        return jsonify(matched=person is not None, status=status, person=person,
                       similarity=None if score is None else round(score, 4), threshold=threshold,
                       elapsed_ms=round((time.perf_counter() - started) * 1000),
                       model='buffalo_l', face_geometry=geometry)
