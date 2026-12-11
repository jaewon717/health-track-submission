# 테스트 실행 안내

프로젝트 루트에서 다음 명령을 실행합니다.

```bash
.venv/bin/python -m pytest -q tests/unit/test_body_input_validation.py tests/integration/test_body_validation_and_persistence.py
.venv/bin/python -m pytest -q tests/unit/test_bmr_tdee_reference.py tests/integration/test_security_and_http_status.py
.venv/bin/python -m pytest -q
```

`tests/conftest.py`의 `app` fixture는 테스트마다 `tmp_path` 아래에 독립적인 SQLite DB를 만들고, 스키마와 검증용 음식·운동 데이터를 준비합니다. `client`는 Flask 테스트 클라이언트, `auth`는 가입·로그인 후 받은 인증 헤더입니다. 식단·운동 저장 테스트는 API로 POST한 뒤 **새 SQLAlchemy 세션**으로 DB를 SELECT하고, 다시 GET API 응답과 비교합니다. 테스트는 개발용 DB에 접속하지 않습니다.

키·체중은 회원가입 정보가 아니라 `POST /api/body-composition`에서 받습니다. 따라서 잘못된 수치의 검증은 이 API와 `backend.dto.body_values`를 대상으로 합니다.

다른 회원의 식단 기록은 인증이 없으면 `401`, 로그인 후 남의 기록 ID로 수정하거나 남의 `user_id`를 쿼리에 넣어 조회하면 `404`를 반환합니다. 실제 기록의 존재를 드러내지 않는 현재 API 정책이므로 `403`으로 바꾸어 테스트하지 않습니다.

현재 `backend.db.connect`는 SQLite 엔진을 생성하며, 스키마 초기화와 마이그레이션도 SQLite 전용입니다. 이 테스트의 통과를 MySQL 저장 검증으로 제출하면 안 됩니다. MySQL 검증이 필요하면 먼저 MySQL용 스키마·마이그레이션과 앱 DB URL 설정을 구현하고, 별도의 테스트 DB 접속 정보를 환경변수로 전달해야 합니다. 운영 DB를 테스트에 사용하지 않습니다.
