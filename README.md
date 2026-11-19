# 인물 정보 관리 웹 프로젝트

React 화면에서 로그인하고 이름·학과·역할을 MySQL에 등록하거나 검색합니다. 관리자는 등록·수정·삭제를, 조회 계정은 검색과 상세 조회를 사용할 수 있습니다. Flask는 PyMySQL에 SQL과 입력값을 별도로 전달합니다.

얼굴 검색에는 InsightFace의 `buffalo_l`을 사용합니다. OpenCV로 사진을 처리하고 SCRFD로 얼굴을 찾은 뒤 ArcFace로 512차원 특징을 추출합니다. 일치한 인물의 ID로 MySQL을 조회해 React에 이름·학과·역할을 표시합니다. 추론은 로컬 CPU에서 실행하며 외부 얼굴 인식 서비스로 사진을 전송하지 않습니다.

관리자가 로그인해 이용 서약을 확인하고 인물 디렉터리에 참가자를 추가합니다. 얼굴 관리에서 참가자를 선택하면 얼굴 등록·교체·삭제를 할 수 있습니다. 웹 회원가입으로 생성한 계정은 조회 권한을 받습니다. 얼굴 등록에는 별도 동의가 필요합니다. 원본 사진은 저장하지 않고, 특징값만 암호화해 `person_face_templates`에 저장합니다. 검색은 로그인한 계정에서 사용합니다.

## 폴더

```text
face_web_project/
  backend/          Flask 진입점, 인증, 직접 SQL, 테스트
    routes/         계정, 얼굴, 인물 API
  frontend/src/     React 진입점과 API 요청
    components/     공통 아이콘과 워드마크
    features/       account, faces, directory 화면
    styles/         문서 공통 스타일
  database/         테이블 정의, SQL 예시, DB 관리 도구
  docs/             실행 방법과 얼굴 인식 연결 구조
  .vscode/          VS Code 실행 설정
  start-mysql.ps1
  start-backend.ps1
  start-frontend.ps1
```

실행 방법은 [docs/RUNNING.md](docs/RUNNING.md), API 계약은 [backend/API_GUIDE.txt](backend/API_GUIDE.txt), SQL 설명은 [database/README.txt](database/README.txt)에 있습니다.

기존 `backend/.env`, 로그인 계정, DB 데이터, 외부 보안 키 파일을 사용합니다. 비밀번호와 키 파일을 소스 저장소에 넣지 마세요. 이 프로젝트의 기본 실행 주소는 로컬 PC입니다.

기본 코사인 유사도 기준은 0.5, 두 후보 사이의 최소 차이는 0.05입니다. `.env`의 `FACE_MATCH_THRESHOLD`, `FACE_MATCH_MARGIN`으로 설정합니다. 실제 참가자 사진으로 조정해야 하며 유사도는 신원 확인 확률이 아닙니다. 얼굴이 없거나 여러 명이면 검색하지 않고, 미등록·모호한 결과에는 인물 정보를 표시하지 않습니다. 얼굴 검색은 계정 로그인을 대체하지 않으며 사진 제시 공격을 판별하는 생체 감지 기능은 포함하지 않습니다.

사전 학습 모델은 비상업 연구용입니다. 모델 제공처와 사용 조건: https://github.com/deepinsight/insightface/tree/master/model_zoo
