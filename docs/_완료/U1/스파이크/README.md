# U1 실측 재현

레포 루트에서 실행한다. 프로젝트 의존성은 바꾸지 않는다. 앱은 Streamlit 1.57.0 그대로다.

`server.py`는 dotenv 로드를 무력화하고 GitHub 점수 접근을 차단한다. 점수 파일은 현재 워크트리의 `data/scores.json`으로 고정한다. `app.graph.builder.get_model`을 가짜 모델로 교체하며 **invoke마다 4초** 지연한다. `.env`를 열지 않고 실제 LLM을 부르지 않는다. `prepare.py`는 기반 커밋 `6833819`를 git으로 읽어 원본·S1 사본을 `/tmp/u1-spike`에 만든다. S1 사본은 상시 disabled 입력과 성공 직후 rerun만 바꾼다. 경로 보정은 임시 사본에만 한다.

```sh
uv run python docs/_완료/U1/스파이크/prepare.py
```

서버는 각각 별도 터미널에서 실행하고 측정이 끝나면 Ctrl-C로 종료한다. 포트는 8610~8619 안에서만 쓴다.

```sh
APP_PASSWORD=test uv run python -c 'exec(open("docs/_완료/U1/스파이크/server.py").read())' /tmp/u1-spike/before.py 8610
APP_PASSWORD=test uv run python -c 'exec(open("docs/_완료/U1/스파이크/server.py").read())' /tmp/u1-spike/s1.py 8611
APP_PASSWORD=test uv run python -c 'exec(open("docs/_완료/U1/스파이크/server.py").read())' app/main.py 8612
```

별도 터미널에서:

```sh
uv run --no-project --with playwright python docs/_완료/U1/스파이크/measure.py 8610 before
uv run --no-project --with playwright python docs/_완료/U1/스파이크/measure.py 8611 s1
uv run --no-project --with playwright python docs/_완료/U1/스파이크/measure.py 8612 after
```

각 명령은 Chromium 두 세션(1280×800, 390×844)에서 로그인 → 첫 생성 → 2번째 생성 → 수정 요청 → 확정을 실행한다. 스크롤을 시험 코드에서 강제로 아래로 보내지 않는다. 버튼·입력 상호작용으로 생기는 스크롤과 앱의 동작을 측정한다. 원본·S1은 `/tmp`의 단일 페이지라 사이드바가 없고, 완성본은 실제 `app/main.py`의 다중 페이지 사이드바가 포함된다. 따라서 x좌표 차이를 스크롤 개선으로 해석하면 안 된다.

`after`는 14개 bbox 전체가 viewport 안인지(x·y 모두), 반영 중 사용자 메시지 bbox가 보이는지, 진행 중 chat_input이 실제 disabled인지, 확정 버튼이 사라지는지, 확정 뒤 scrollTop이 0보다 큰지 단언한다. 확정 복사용 expander를 펼쳐 모든 팀원과 점수 없는 텍스트도 확인한다. 단언 실패 시 종료 코드가 0이 아니다.

결과는 이 디렉터리의 `before.json`, `s1.json`, `after.json`에, 화면은 형제 `화면/`에 저장한다. 수치는 CSS px 단위이며 렌더 타이밍에 따라 약간 달라질 수 있다. 원본·S1 JSON은 착수 전 실측이며, `after.json`은 최종 코드 `c3c2896`과 같은 코드로 다시 실행한 결과다. 표는 `../완료보고.md`와 `../착수서.md`에 있다.
