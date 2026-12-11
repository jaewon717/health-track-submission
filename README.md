# HealthTrack

HealthTrack은 목표별 식단·운동 추천, 식사 및 운동 기록, 체성분 변화와 주간 진행도를 제공하는 캡스톤 프로젝트입니다.

## 구성

- `frontend/`: HTML, CSS, JavaScript 웹 화면
- `backend/`: Flask API, SQLAlchemy, 인증 및 추천 로직
- `database/`: SQLite 스키마·마이그레이션, 식품·운동 초기 데이터와 출처
- `tests/`: 단위, API·DB 통합, 브라우저 테스트
- `docs/`: API 명세와 계약 테스트에 사용하는 검증용 응답 예시

## 로컬 실행

Python 3.12 환경에서 저장소 루트를 기준으로 실행합니다.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m backend.manage create-env
python scripts/prepare_catalogs.py
python -m backend.manage init-db
python -m backend.manage seed-master
python -m backend.manage seed-domestic
python -m flask --app backend.app:create_app run --port 5000
```

브라우저에서 http://127.0.0.1:5000/ 에 접속합니다. 기존 `.env`가 있으면 생성 단계는 건너뜁니다. 초기 DB에는 식품·운동 카탈로그가 설치되며 회원 데이터는 직접 가입한 뒤 생성됩니다.

```sh
python -m pytest -q
```

[OpenAPI 명세](docs/semester-2/05-domestic-training/openapi.json) · [국내 식품 데이터 출처](database/domestic_sources.json) · [USDA 및 운동 데이터 출처](database/master_sources.json)
