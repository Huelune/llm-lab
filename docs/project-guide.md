# llm-lab 프로젝트 설명서

이 문서는 저장소의 실제 코드와 설정(`pyproject.toml`, `.env.example`, `src/llm_lab/`, `scripts/`)을 읽고
정리한 설명입니다. 화면 사용법은 [README](../README.md)에 자세히 있고, 이 문서는 "어떻게 만들어져 있고
어떤 순서로 도는지"를 중심으로 설명합니다. 코드를 바꾸면 이 문서의 해당 절도 함께 고칩니다.

## 1. 목적

회사 LLM은 사내망에서만 쓰는 OpenAI 호환 API입니다. 이 프로젝트는 그 LLM을 두 가지로 씁니다.

1. **연결·기능 점검 (`llm-probe`)**: 주소·키·모델 설정이 맞는지, 채팅·스트리밍·tool calling·JSON 출력을
   지원하는지, 컨텍스트 길이가 얼마인지 확인합니다.
2. **Polyspace 수정 제안 서비스 (`llm-fix-server`)**: Polyspace 결과 엑셀의 지적(RTE, MISRA C:2012,
   CodeMetrics)마다 LLM에게 "수정" 또는 "수정 불필요"를 판단하게 하고, 수정이면 diff를 보여 준 뒤 고른
   수정을 `git apply`로 적용할 수 있는 패치 파일로 내려 줍니다.

두 도구가 함께 쓰는 설정 로딩과 OpenAI 클라이언트 생성 코드는 다른 코드에서도 가져다 쓸 수 있습니다
(README의 "코드에서 사용하기").

## 2. 구성

```
pyproject.toml          패키지 정의, 실행 명령 2개, ruff·pytest 설정
.env.example            접속 설정 견본 (.env로 복사해 채움, .env는 커밋 안 됨)
src/llm_lab/
  config.py             .env + OS 환경변수 → Settings
  client.py             Settings → 회사 LLM용 OpenAI 클라이언트
  probe.py              llm-probe 명령, LLM 오류 분류(classify_error)
  web.py                llm-fix-server 명령, FastAPI 화면·주소
  pages.py              화면 HTML (템플릿 엔진 없이 문자열로 만듦)
  folder_picker.py      윈도우 폴더 선택 창 (별도 프로세스)
  polyspace.py          결과 엑셀에서 고른 종류의 결과 시트 읽기
  conditions.py         조건 시트 읽기 (지금은 Code Metrics 단계)
  sources.py            소스 폴더에서 엑셀에 나온 파일 찾기·디코딩
  kinds/                시트 종류 정의 (rte, misra, codemetrics) + 공통 틀(base)
  fixer.py              묶음 하나를 LLM에 보내고 답을 수정(Edit)으로 바꾸는 엔진
  cfunction.py          C 함수 범위 찾기와 LLM 함수 코드 확인 (CodeMetrics)
  worker.py             행을 묶음으로 나눠 뒤에서 처리하는 작업자
  store.py              SQLite 저장 (작업·소스·행·결과 캐시)
  patch.py              고른 수정 → git apply용 패치, 같은 줄 충돌 판정
  transcript.py         LLM과 오간 대화를 Markdown 파일로 남김
scripts/
  peek_conditions.py    엑셀의 조건 시트를 한 화면에 요약 (읽기만)
  peek_metrics.py       엑셀의 CodeMetrics 결과 시트를 지표별로 요약 (읽기만)
tests/                  pytest 테스트, 가짜 LLM 서버, 시트 종류별 견본 데이터
docs/superpowers/       기능별 설계(specs)와 구현 계획(plans) 기록
docs/company-checklist.md  초기에 회사에서 할 일(점검 결과·질문지)을 정리한 안내
todo.md                 사용자가 회사 PC에서 직접 돌릴 절차
```

의존성(`pyproject.toml`): Python 3.14 이상, `openai`(3.x), `fastapi`, `uvicorn`, `python-multipart`,
`openpyxl`, `python-dotenv`. 개발용으로 `pytest`, `ruff`, `httpx`. 패키지 관리는 `uv`입니다.

## 3. 설치와 실행

```bash
uv sync                       # 의존성 설치 (.venv 생성)
copy .env.example .env        # Windows cmd. 값은 4절 참고
uv run llm-probe              # 연결·기능 점검
uv run llm-fix-server         # 수정 제안 서비스 (브라우저가 http://127.0.0.1:8000/ 을 엶)
```

- 명령은 프로젝트 루트에서 실행합니다. `.env`는 현재 폴더에서만 읽고, 서비스의 DB와 대화 기록도
  현재 폴더 기준 `private/` 아래에 생깁니다.
- `llm-probe` 옵션: `--verbose`(응답 원문 JSON 출력), `--output FILE`(화면 내용을 UTF-8 파일로도 저장),
  `--context`(컨텍스트 길이를 8천 → 1만 6천 → … → 25만 6천 토큰으로 늘려 가며 실측, 요청마다 최대 300초).
  종료 코드는 기본 채팅이 성공하면 0, 아니면 1입니다.
- `llm-fix-server` 옵션: `--port N`(기본 8000), `--no-browser`(브라우저 자동 열기 안 함).
  서버는 `127.0.0.1`에만 열리고, Host 헤더도 `127.0.0.1`·`localhost`만 받습니다(DNS 리바인딩 방지).
- 조건 시트 확인 스크립트: `uv run python scripts/peek_conditions.py "엑셀.xlsx" [misra] [metric] [rte]`,
  `uv run python scripts/peek_metrics.py "엑셀.xlsx"`. 둘 다 화면 캡처를 회사 밖으로 보내는 것을 전제로,
  숫자·개수·공개 표준 용어만 찍고 나머지 글은 길이만 찍습니다.

## 4. 설정

`config.py`가 `.env`를 읽은 뒤, 값이 비어 있지 않은 OS 환경변수로 덮어씁니다. 빈 문자열은 없는 값입니다.

| 변수 | 필수 | 처리 |
|---|---|---|
| `LLM_BASE_URL` | 예 | 끝의 `/`와 `/chat/completions`를 잘라 `/v1`까지만 씀 |
| `LLM_MODEL` | 예 | 요청에 넣을 모델명 |
| `LLM_API_KEY` | 아니요 | 비우면 `Authorization` 헤더 자체를 보내지 않음 |
| `LLM_TIMEOUT` | 아니요 | 초 단위, 0보다 큰 유한한 숫자. 기본 60 |
| `LLM_VERIFY_SSL` | 아니요 | `true/1/yes/on` 또는 `false/0/no/off`. 기본 true |
| `LLM_ENABLE_THINKING` | 아니요 | 주면 모든 채팅 요청 본문에 `chat_template_kwargs.enable_thinking`을 붙임 |

- 필수 값이 없거나 값이 잘못되면 `ConfigError`로 멈추고, `.env`가 현재 폴더에 없으면 그 사실을 덧붙입니다.
  `.env`가 UTF-8이 아니면 UTF-8로 저장하라고 안내합니다.
- `client.py`는 SDK가 읽는 `OPENAI_ORG_ID`·`OPENAI_PROJECT_ID` 헤더를 지우고 인증 헤더를 명시해, 개인 OpenAI
  설정이 회사 키를 덮어쓰지 않게 합니다. 프록시(`HTTP(S)_PROXY`, `NO_PROXY`)는 그대로 적용됩니다.
- 서비스 내부 값(코드 상수): 작업자 스레드 2개, LLM 대기 RTE·MISRA 120초 / CodeMetrics 300초,
  파일이 2,000줄 이하면 파일 전체를 보내고 더 길면 지적된 줄이 든 함수(못 찾으면 앞뒤 60줄)만 보냄.
  CodeMetrics는 함수가 1,000줄을 넘으면 LLM에 보내지 않고 "직접 나누세요" 오류로 둠.
  LLM 요청은 SDK 자체 재시도 1번(`llm-probe`는 0번).

## 5. 수정 제안 서비스의 실행 흐름

### 5.1 작업 만들기 (`POST /results`, `web.py`)

1. 폼에서 엑셀 파일, 소스 최상위 폴더, 시트 종류(`rte`/`misra`/`codemetrics`), 분석 대상(체크 상자)을 받습니다.
   종류나 대상이 없거나 폴더가 없으면 오류 화면(400)을 돌려줍니다.
2. `polyspace.read_sheet`가 이름이 `_Result`로 끝나고 종류 낱말(`rte`, `misra`, `metric`)이 들어가며 필수 열이
   있는 첫 시트를 찾습니다(헤더는 위 30행 안에서 찾고 대소문자·공백·끝 콜론은 무시). 종류의 `prepare`가
   엑셀 전체에서 조건 시트를 읽고, 행마다 `read_row`가 대상이면 `Finding`, 아니면 뺀 이유를 돌려줍니다.
   고르지 않은 대상도 뺀 이유로 세어 작업 메모에 개수로 남깁니다.
3. `sources.load_from_folder`가 엑셀에 나온 파일 이름만 폴더에서 찾습니다. 점으로 시작하는 폴더는 건너뛰고,
   같은 이름이 여럿이면 엑셀 경로와 끝부분이 가장 길게 맞는 것을 고르며, 동점이면 "고를 수 없음"으로
   남깁니다. 소스는 UTF-8(BOM 포함) → CP949 순으로 디코딩하고, CRLF·LF가 섞이면 거부합니다.
4. 짝이 없는 행은 `no_source`(화면의 "확인 필요"), 나머지는 `pending`으로, 종류의 `group_key`에 따라 묶음 키를
   붙여 저장합니다. 읽은 소스 원문도 작업에 함께 저장해, 나중에 폴더의 소스가 바뀌어도 결과와 패치는 분석
   당시 기준으로 남습니다.
5. 작업자를 시작하고 `/results/{작업 번호}`로 보냅니다. 이 화면은 처리 중 5초마다 새로 고쳐집니다.

### 5.2 묶음 처리 (`worker.py`, `fixer.py`)

1. `Worker.start`가 `pending` 행을 묶음 키로 모읍니다. 키가 없는 행은 혼자 묶음입니다. 묶음은 중요한 대상
   (Red, Mandatory, Fail …)부터, 같으면 엑셀 행 순으로 데몬 스레드 2개에 줄 세웁니다.
2. 작업자는 `claim_rows`로 묶음의 행을 한꺼번에 `running`으로 바꿔야 처리합니다. 이미 다른 작업자가 가져갔거나
   작업이 멈췄으면 건너뜁니다.
3. `fixer.make_request`가 줄 번호를 확인하고(없거나 파일 밖이면 그 행은 오류) 시스템 메시지(영어)와 사용자
   메시지(지적 정보 + 줄 번호를 붙인 코드)를 만듭니다.
4. 캐시 키는 종류·답 처리 버전·모델·원본 파일 sha256·보내는 메시지 원문을 이어 붙여 만든 sha256입니다. 엑셀 행 번호는 들어가지
   않으므로, 같은 파일의 같은 지적은 LLM을 다시 부르지 않고 저장된 결과를 씁니다.
5. `propose_fixes`가 `response_format=json_schema`(strict)로 요청합니다. 답에서 지적별 `decision`(`fix`/`no_fix`)과
   한국어 `reason`을 읽고, `fix`가 있으면 수정안(`original` → `replacement`)을 원본에서 위치를 찾아 `Edit`로
   바꾼 뒤 diff를 만듭니다. 답을 쓸 수 없으면(형식 오류, 길이 제한으로 잘림, 위치 못 찾음, 소스 인코딩으로 쓸
   수 없는 문자, 빠진 번호) 이유를 붙여 **한 번만** 다시 묻고, 그래도 안 되면 그 묶음을 오류로 둡니다.
6. 네트워크·SSL·인증 오류(`FatalLLMError`)는 나머지 묶음도 실패할 것이므로 작업 전체를 멈추고, 그 묶음은
   `pending`으로 되돌려 "이어서 처리" 때 다시 합니다. 그 밖의 LLM 서버 오류는 그 묶음만 오류로 둡니다.
7. 묶음마다 대화 기록(보낸 메시지, 응답, 원문 JSON, 결과 한 줄, API 키 없음)을
   `private/llm-logs/`에 Markdown으로 남깁니다. 기록을 못 남겨도 처리는 계속합니다.
8. 남은 `pending`·`running` 행이 없으면 작업을 `done`으로 닫습니다.

### 5.3 시트 종류별 차이 (`kinds/`)

`kinds/base.py`의 `Kind`가 종류마다 다른 것(읽을 시트·열, 대상 고르기, 배지 색, LLM 지시문, 묶는 방법, 보낼 코드
범위, 답 형식과 처리, 대기 시간, "수정 모두 선택" 대상)을 한곳에 모읍니다. 새 종류는 파일 하나를 더하고
`kinds/__init__.py`의 `KINDS`에 넣습니다.

| 종류 | 대상(처음 체크) | 묶는 기준 | 특징 |
|---|---|---|---|
| RTE | Red, Orange (둘 다) | 행마다 따로 | `TYPE`이 red/orange check인 행만 |
| MISRA C:2012 | Mandatory, Required, Advisory (앞의 둘) | 같은 파일·같은 줄 | 조건 시트(`Guideline`, `Mode` 열)에서 규칙별 분류와 적용 여부를 읽음. 꺼진 규칙은 뺌. 조건 시트가 없으면 결과 시트 분류를 씀 |
| CodeMetrics | Fail, 가운데, 단계 모름 (모두) | 같은 파일·같은 함수 | 조건 시트의 범위 열·판정 열로 `Actual Value`의 단계를 정함. Pass와 함수 없는 행은 뺌. LLM이 함수(위 주석 포함)를 통째로 다시 쓰고 서버가 바뀐 줄만 남김. 이름·인자·반환형이 바뀌거나 위 주석이 빠지거나 중괄호 짝이 틀리면 다시 물음. 부르는 곳 수 지표는 늘 "수정 불필요". 가운데 단계는 "수정 모두 선택"이 고르지 않음 |

조건 시트의 열·기준은 엑셀마다 다를 수 있으므로 코드에 고정하지 않고 작업마다 읽습니다. 결과 시트와 조건
시트의 지표 이름이 다르면 낱말로, 그래도 안 되면 한도 값으로 짝짓습니다(`kinds/codemetrics.py`,
`conditions.py`).

### 5.4 멈춤·이어서 처리·재시작

- "멈춤"(`POST /results/{id}/stop`): 작업을 `stopped`로 바꿉니다. 줄 서 있던 묶음은 건너뛰고, 이미 LLM 답을 기다리던
  묶음은 끝까지 처리됩니다.
- "이어서 처리"/"오류 행 다시 시도"(`POST /results/{id}/retry`): 소스가 있는 오류 행을 `pending`으로 돌리고 다시
  시작합니다.
- 서버를 껐다 켜면 `Store.recover`가 `running` 행을 `pending`으로 되돌리고, `running` 작업을 이어서 처리합니다.
  그래서 끌 때 처리 중이던 묶음을 기다리지 않고 바로 끝낼 수 있습니다(데몬 스레드).

### 5.5 패치 만들기 (`POST /results/{id}/fixes.patch`, `patch.py`)

- 체크한 행 중 결과가 `fix`인 것만 모아 파일별로 수정을 합칩니다. 경로는 고른 소스 폴더 기준 상대 경로입니다.
- 원본의 인코딩·BOM·줄바꿈(CRLF/LF)을 그대로 살려 바이트 단위 diff를 만듭니다. 그래서 적용은
  `git -c core.autocrlf=false apply`로 합니다.
- 서로 다른 행의 수정이 같은 줄을 고치면 함께 넣을 수 없어 409 오류로 알립니다. 화면의 "수정 모두 선택"은 중요한
  대상부터, 그다음 엑셀 행 순서로 겹치지 않는 것만 고릅니다.

### 5.6 화면과 주소

| 주소 | 내용 |
|---|---|
| `GET /` | 새 분석 폼, 최근 작업 10개, 최근 쓴 소스 폴더 목록 |
| `GET /results` | 작업 목록 (최근 100개) |
| `GET /results/{id}` | 작업 결과 ("한눈에 보기" 탭과 "자세히 보기 (diff)" 탭) |
| `GET /api/results/{id}` | 같은 결과를 JSON으로 |
| `POST /pick-folder` | 폴더 선택 창 열기. 화면 스크립트가 붙이는 전용 헤더가 있어야 하고 한 번에 하나만 |

오류는 화면에 "무엇이 문제인지 / 할 일" 두 줄로 보이고, 개발자용 내용과 대화 기록 파일 이름은 "자세히 (개발자용)"을
펼쳐야 보입니다.

## 6. 저장되는 것

| 위치 | 내용 | git |
|---|---|---|
| `.env` | 접속 주소·키 | 제외 |
| `private/fixer.db` | SQLite(WAL). 표 4개: `jobs`(작업), `files`(분석 당시 소스 원문), `rows`(행·상태·결과), `cache`(LLM 결과 재사용) | 제외 |
| `private/llm-logs/` | 묶음마다 대화 기록 Markdown (`시각_job작업번호_row엑셀행.md`) | 제외 |
| `probe-result*.txt`, `*.xlsx` 등 | 점검 결과와 엑셀 | 제외 |

DB에는 스키마 버전(지금 3)이 있습니다. 예전 DB는 켤 때 없는 칸을 더해 올리고, 더 새 프로그램이 만든 DB면
"코드를 받으세요"라고 알리고 멈춥니다. 행 상태는 `pending` → `running` → `done`/`error`, 소스를 못 찾은 행은
`no_source`입니다. 작업 상태는 `running`/`stopped`/`done`입니다.

## 7. 검증 방법

```bash
uv run pytest
uv run ruff check
uv run ruff format --check src tests scripts
```

- 테스트는 가짜 LLM HTTP 서버(`tests/fake_llm.py`)와 시트 종류별 견본 데이터(`tests/*_fixtures.py`)를 쓰므로
  사내망과 키 없이 돕니다. 임시 폴더는 프로젝트 안 `.pytest-tmp`를 씁니다(`pyproject.toml`).
- 테스트 파일은 모듈별로 있습니다: 설정·클라이언트·점검, 엑셀 읽기·조건 시트, 소스 찾기, 엔진·수정 위치 찾기,
  C 함수 범위, 시트 종류별 답 처리, 작업자, 저장소, 패치, 화면·주소, 대화 기록, 두 확인 스크립트.
- 회사 PC에서의 실제 확인(실제 LLM, 실제 엑셀)은 사용자가 `todo.md`의 절차로 돌리고 개수와 종류만 돌려줍니다.
- `ruff format`은 Markdown도 바꾸므로 `src tests scripts`만 대상으로 합니다.

## 8. 바꿀 때 지킬 것

- 이 저장소는 공개 저장소로 다룹니다. 회사 자료(엑셀, 주소, 소스, 응답 원문)는 커밋하지 않고, `.gitignore`가 이를
  막습니다. 회사 밖으로 캡처해 보낼 출력에는 숫자·개수·공개 표준 용어만 찍습니다.
- 조건 시트의 문턱 값·목록·열 이름은 코드에 고정하지 않고 작업마다 엑셀에서 읽습니다.
- LLM 답을 처리하는 방식을 바꾸면 그 종류의 `prompt_version`을 올려, 예전 캐시 결과를 쓰지 않게 합니다.
- DB 칸을 더하면 `store.py`의 `SCHEMA_VERSION`을 올리고 `ADDED_COLUMNS`에 넣습니다.
