"""OpenAI 호환 서버의 GET /models로 모델 ID 목록을 본다 (표준 라이브러리만 쓴다).

    python scripts/list_models.py

기본 URL과 API 키를 물어본다. 키는 화면에 보이지 않게 받고, 찍거나 파일에 쓰지 않는다.
오류는 종류와 할 일만 찍는다(원문에는 주소가 들어 있을 수 있음).
"""

from __future__ import annotations

import json
import os
import ssl
import urllib.error
import urllib.request
from getpass import getpass

TIMEOUT = 30
WIDTH = 118
SCREEN_LINES = 36


def models_url(base_url: str) -> str:
    """서버 설정과 같이 끝의 /chat/completions를 잘라 내고 /models를 붙인다."""
    return base_url.strip().rstrip("/").removesuffix("/chat/completions") + "/models"


def fetch_ids(base_url: str, api_key: str, timeout: float = TIMEOUT) -> list[str]:
    # 키가 없으면 인증 헤더를 빼는 것도 서버와 같다
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    request = urllib.request.Request(models_url(base_url), headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = json.load(response)
    return sorted({str(item["id"]) for item in body["data"]})


def http_hint(code: int) -> str:
    if code in (401, 403):
        return "키나 권한을 확인하세요"
    if code == 404:
        return "기본 URL을 확인하세요 (보통 /v1 까지)"
    return "서버 상태를 확인하세요"


def layout(ids: list[str]) -> list[str]:
    """한 화면에 들어가게, 줄이 넘치면 여러 칸으로 나눠 찍는다."""
    if len(ids) <= SCREEN_LINES:
        return ids
    width = max(map(len, ids)) + 2
    columns = max(1, WIDTH // width)
    rows = -(-len(ids) // columns)
    return ["".join(name.ljust(width) for name in ids[r::rows]).rstrip() for r in range(rows)]


def main() -> int:
    base_url = input("기본 URL: ").strip()
    api_key = getpass("API 키 (화면에 안 보임, 없으면 Enter): ").strip()
    # 고정 명령(cls/clear)만 쓰므로 os.system으로 충분하다
    os.system("cls" if os.name == "nt" else "clear")
    if not base_url.startswith(("http://", "https://")):
        print("기본 URL은 http:// 또는 https://로 시작해야 합니다")
        return 2
    try:
        ids = fetch_ids(base_url, api_key)
    except urllib.error.HTTPError as error:
        print(f"HTTP 오류 {error.code}: {http_hint(error.code)}")
        return 1
    except urllib.error.URLError as error:
        kind = "인증서 오류" if isinstance(error.reason, ssl.SSLError) else "연결 실패"
        print(f"{kind}: 주소, 네트워크, 프록시를 확인하세요")
        return 1
    except TimeoutError:
        print(f"시간 초과({TIMEOUT}초): 주소와 네트워크를 확인하세요")
        return 1
    except (ValueError, KeyError, TypeError):
        print("응답이 모델 목록 형식이 아닙니다: 기본 URL을 확인하세요")
        return 1
    print(f"모델 {len(ids)}개")
    print("\n".join(layout(ids)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
