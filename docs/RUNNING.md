# 실행 방법

IntelliJ와 VS Code에서 프로젝트 루트 폴더를 엽니다. 아래 PowerShell 명령은 프로젝트 루트에서 시작합니다.

## 기존 환경 실행

프로젝트 폴더의 PowerShell에서 MySQL을 시작합니다.

```powershell
powershell -ExecutionPolicy Bypass -File .\start-mysql.ps1
```

IntelliJ에 `Backend - Flask` 실행 구성이 있으면 선택해 실행합니다. 인터프리터는 `backend/.venv-windows/Scripts/python.exe`, 실행 파일은 `backend/app.py`, 작업 폴더는 `backend`입니다. 터미널에서도 실행할 수 있습니다.

```powershell
.\backend\.venv-windows\Scripts\python.exe .\backend\app.py
```

VS Code에서는 F5의 `Frontend - React`를 선택합니다. 또는 별도 PowerShell에서 다음 명령을 실행합니다.

```powershell
cd .\frontend
npm.cmd run dev
```

브라우저는 `http://127.0.0.1:5173`으로 접속합니다. `/api` 요청은 Vite가 Flask의 `127.0.0.1:5000`으로 전달합니다. 같은 서버를 이미 실행했다면 중복 실행하지 않습니다. MySQL은 Windows를 다시 켠 뒤 시작 스크립트로 실행해야 합니다.

## 계정 관리

웹 회원가입은 조회 전용 계정을 생성합니다. 기존 관리자 계정으로 로그인하면 얼굴을 등록하거나 삭제할 수 있습니다. 관리자 계정 생성 등 로컬 계정 관리가 필요하면 프로젝트 루트에서 실행합니다. YOUR_ADMIN_ID와 YOUR_VIEWER_ID를 사용할 아이디로 바꾸세요. 비밀번호는 터미널에서 직접 입력합니다.

```powershell
.\backend\.venv-windows\Scripts\python.exe .\backend\manage.py create-user YOUR_ADMIN_ID --role admin
.\backend\.venv-windows\Scripts\python.exe .\backend\manage.py create-user YOUR_VIEWER_ID --role viewer
```

기존 계정의 비밀번호를 변경하려면 다음 명령을 사용합니다. 해당 계정의 기존 로그인 세션도 만료됩니다.

```powershell
.\backend\.venv-windows\Scripts\python.exe .\backend\manage.py reset-password YOUR_ADMIN_ID
```

## 얼굴 등록과 검색

현재 PC에는 모델과 얼굴 특징 테이블이 준비되어 있습니다. 관리자로 로그인하고 이용 서약을 확인합니다. 인물 디렉터리에 참가자를 등록한 뒤 얼굴 관리에서 참가자를 선택합니다. 얼굴 등록하기 → 등록 동의 → 촬영 또는 사진 선택 → 이 얼굴 등록 순서로 저장합니다. 얼굴로 인물 조회에서 촬영하거나 사진을 선택해 조회합니다. 얼굴 삭제는 얼굴 관리에서 진행합니다.

IntelliJ 터미널에서도 등록할 수 있습니다. MySQL을 실행하고 프로젝트 루트에서 인물 ID와 사진 경로를 지정합니다.

```powershell
.\backend\.venv-windows\Scripts\python.exe .\backend\manage.py enroll-face 13 "C:\사진\얼굴.jpg"
```

예시의 ID와 파일 경로를 바꿔 실행하세요. 터미널에 표시된 인물과 참가자의 동의를 확인한 뒤 `y`를 입력하면 등록됩니다. 기존 얼굴 특징이 있으면 교체합니다.

다른 환경에서 처음 얼굴 인식을 준비할 때는 패키지 설치 후 프로젝트 루트에서 실행합니다.

```powershell
.\backend\.venv-windows\Scripts\python.exe .\backend\setup_face_models.py
.\backend\.venv-windows\Scripts\python.exe .\backend\manage.py init-face-key
.\backend\.venv-windows\Scripts\python.exe .\database\manage_db.py apply
```

얼굴 암호화 키 `face-template.key`는 `FACE_WEB_SECRETS_FILE`의 폴더에 보관합니다. 기존 얼굴 특징을 계속 사용하려면 이 키도 유지해야 합니다. 공식 buffalo_l 가중치는 비상업 연구용입니다.

## 다른 PC에 구성할 때

Python, Node.js, MySQL을 준비하고 `database/schema.sql`로 테이블을 생성합니다. 실행용 DB 계정에는 대상 DB의 SELECT·INSERT·UPDATE·DELETE 권한을 부여합니다. 기존 PC에서는 스키마를 다시 적용할 필요가 없습니다.

```powershell
py -3.13 -m venv backend/.venv-windows
.\backend\.venv-windows\Scripts\python.exe -m pip install -r backend/requirements.txt
```

`backend/.env.example`을 참고해 새 `.env`를 작성합니다. 이미 있는 `.env`를 덮어쓰지 않습니다. `FACE_WEB_SECRETS_FILE`은 사용할 PC의 로컬 보안 키 파일 경로로 지정한 뒤 `manage.py init-secrets`로 준비합니다. 기존 키 파일은 재생성하지 않습니다.

프론트엔드는 `frontend` 폴더에서 `npm.cmd ci`로 설치합니다. 설치 패키지 버전은 `package-lock.json`을 따릅니다. 이 PC의 `start-mysql.ps1`은 기존 로컬 MySQL 설치 경로를 찾아 실행하는 도우미이므로 다른 PC에서는 해당 PC의 MySQL 실행 방식에 맞춥니다.
