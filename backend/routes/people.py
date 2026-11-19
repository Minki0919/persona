"""동의한 인물의 목록 조회와 관리자용 인물 등록·수정·삭제."""

from flask import jsonify, request

import api_queries as sql
from db import transaction


def register_person_routes(app, require_login, json_body):
    @app.get('/api/persons')
    @require_login()
    def persons():
        query = request.args.get('q', '').strip()
        department = request.args.get('department', '').strip()
        if len(query) > 100 or len(department) > 100:
            raise ValueError('검색어는 100자 이하여야 합니다.')
        # 통합 검색은 LIKE, 학과 필터는 입력값이 있을 때만 정확히 비교한다.
        pattern = '%' + query + '%'
        with transaction() as cursor:
            cursor.execute(sql.SEARCH_PERSONS, (pattern, pattern, pattern, department, department))
            rows = cursor.fetchall()
        return jsonify(rows)

    @app.get('/api/persons/<int:person_id>')
    @require_login()
    def detail(person_id):
        with transaction() as cursor:
            cursor.execute(sql.PERSON, (person_id,))
            person = cursor.fetchone()
        if person is None:
            return jsonify(error='조회 가능한 인물이 없습니다.'), 404
        return jsonify(person)

    @app.post('/api/persons')
    @require_login(admin=True)
    def register():
        data = json_body()
        if (data.get('consent') is not True
                or data.get('notice_version') != app.config['NOTICE_VERSION']):
            raise ValueError('현재 안내문을 확인하고 참가자 동의를 체크하세요.')
        values = person_fields(data)
        with transaction() as cursor:
            cursor.execute(sql.INSERT_PERSON, (*values, app.config['NOTICE_VERSION']))
            person_id = cursor.lastrowid
        return jsonify(id=person_id, message='인물 정보를 저장했습니다.'), 201

    @app.put('/api/persons/<int:person_id>')
    @require_login(admin=True)
    def update(person_id):
        values = person_fields(json_body())
        with transaction() as cursor:
            cursor.execute(sql.LOCK_PERSON, (person_id,))
            if not cursor.fetchone():
                return jsonify(error='등록된 인물이 아닙니다.'), 404
            cursor.execute(sql.UPDATE_PERSON, (*values, person_id))
        return jsonify(message='정보를 수정했습니다.')

    @app.delete('/api/persons/<int:person_id>')
    @require_login(admin=True)
    def delete(person_id):
        # 연결된 얼굴 특징은 DB 외래 키의 CASCADE로 함께 정리된다.
        with transaction() as cursor:
            cursor.execute(sql.LOCK_PERSON, (person_id,))
            if not cursor.fetchone():
                return jsonify(error='등록된 인물이 아닙니다.'), 404
            cursor.execute(sql.DELETE_PERSON, (person_id,))
        return jsonify(message='인물 정보를 삭제했습니다.')


def person_fields(data):
    """등록과 수정에 같은 공백 처리와 100자 제한을 적용한다."""
    values = tuple(data.get(key, '') for key in ('name', 'department', 'role'))
    if (any(not isinstance(value, str) or len(value.strip()) > 100 for value in values)
            or not values[0].strip()):
        raise ValueError('이름은 필수이며 각 항목은 100자 이하여야 합니다.')
    return tuple(value.strip() for value in values)
