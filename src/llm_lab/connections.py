"""LLM 연결 값과 연결 목록 JSON 저장소."""

from __future__ import annotations

import hashlib
import io
import json
import os
import threading
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path

import openai
from dotenv import dotenv_values

from llm_lab.client import get_client
from llm_lab.config import (
    DEFAULT_PROJECT_HEADER,
    DEFAULT_TIMEOUT,
    ConfigError,
    Settings,
    settings_from_env,
)
from llm_lab.probe import (
    AUTH_ERROR,
    NETWORK_ERROR,
    PATH_ERROR,
    SSL_ERROR,
    check_chat,
    classify_error,
)

# .env의 연결. 비개발자가 쓰는 화면이라 "기본 연결"로 부른다.
# 예전 작업에 적힌 ".env"도 같은 연결이다
ENV_NAME = "기본 연결"
LEGACY_ENV_NAME = ".env"
_WRITE_FAILED = "연결 설정을 저장하지 못했습니다. 데이터 폴더에 쓸 수 있는지 확인하세요."
ENV_READ_ONLY = _ENV_READ_ONLY = (
    "기본 연결은 여기서 바꿀 수 없습니다. 서버를 설치한 담당자가 설정 파일에서 바꿉니다."
)
_ENV_RESERVED = "'기본 연결'은 정해진 이름이라 쓸 수 없습니다."
_ENV_TAKEN = "기본 연결이 쓰고 있는 이름입니다. 다른 이름을 적으세요."


@dataclass(frozen=True)
class Connection:
    name: str
    client_kind: str
    base_url: str
    api_key: str = field(repr=False)
    model: str
    project_id: str = field(default="", repr=False)
    project_header: str = DEFAULT_PROJECT_HEADER
    api_version: str = ""
    timeout: float = DEFAULT_TIMEOUT
    verify_ssl: bool = True
    enable_thinking: bool | None = None
    read_only: bool = False

    def settings(self, base: Settings) -> Settings:
        """base의 workers·follow_ups에 이 연결의 값을 얹은 Settings."""
        return replace(
            base,
            base_url=self.base_url,
            api_key=self.api_key,
            model=self.model,
            timeout=self.timeout,
            verify_ssl=self.verify_ssl,
            enable_thinking=self.enable_thinking,
            project_id=self.project_id,
            project_header=self.project_header,
            client_kind=self.client_kind,
            api_version=self.api_version,
        )

    def fingerprint(self) -> str:
        """모든 값의 sha256. 값이 바뀌면 클라이언트 캐시를 버리는 데 쓴다."""
        text = json.dumps(asdict(self), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(text.encode("utf-8")).hexdigest()


def connection_from_settings(name: str, settings: Settings, read_only: bool) -> Connection:
    return Connection(
        name=name,
        client_kind=settings.client_kind,
        base_url=settings.base_url,
        api_key=settings.api_key,
        model=settings.model,
        project_id=settings.project_id,
        project_header=settings.project_header,
        api_version=settings.api_version,
        timeout=settings.timeout,
        verify_ssl=settings.verify_ssl,
        enable_thinking=settings.enable_thinking,
        read_only=read_only,
    )


def connection_from_form(form: Mapping[str, str], keep: Connection | None = None) -> Connection:
    """폼 값을 settings_from_env와 같은 규칙으로 검사해 Connection으로 만든다.

    api_key·project_id가 비어 있고 keep이 있으면 keep의 값을 쓴다. 단 주소나 접속 방식이
    바뀌었으면 저장된 키·프로젝트 ID를 새 곳으로 보내지 않는다 (키가 비어 있으면 다시 묻는다).
    """
    name = form.get("name", "").strip()
    if not name:
        raise ConfigError("연결 이름을 적으세요")
    if keep is not None:
        # 비교는 저장된 모양(settings_from_env 규칙)으로 한다. 주소·방식만 먼저 정리해 얻는다
        target = settings_from_env(
            {
                "LLM_BASE_URL": form.get("base_url", ""),
                "LLM_MODEL": form.get("model", "") or keep.model,
                "LLM_CLIENT": form.get("client_kind", ""),
                "LLM_API_KEY": form.get("api_key", "") or keep.api_key,
            },
            require_connection=False,
        )
        if (target.base_url, target.client_kind) != (keep.base_url, keep.client_kind):
            if not form.get("api_key", "").strip() and keep.api_key:
                raise ConfigError("주소나 접속 방식을 바꾸면 키를 다시 입력하세요.")
            keep = None
    settings = settings_from_env(
        {
            "LLM_BASE_URL": form.get("base_url", ""),
            "LLM_MODEL": form.get("model", ""),
            "LLM_API_KEY": form.get("api_key", "") or (keep.api_key if keep else ""),
            "LLM_PROJECT_ID": form.get("project_id", "") or (keep.project_id if keep else ""),
            "LLM_PROJECT_HEADER": form.get("project_header", ""),
            "LLM_TIMEOUT": form.get("timeout", ""),
            "LLM_VERIFY_SSL": form.get("verify_ssl", ""),
            "LLM_ENABLE_THINKING": form.get("enable_thinking", ""),
            "LLM_CLIENT": form.get("client_kind", ""),
            "LLM_API_VERSION": form.get("api_version", ""),
        }
    )
    return connection_from_settings(name, settings, read_only=False)


# 연결 하나를 이루는 .env 키.
# 서버 설정(LLM_WORKERS·LLM_FOLLOW_UPS)은 PC마다 정하므로 주고받지 않는다
_CONNECTION_KEYS = (
    "LLM_CLIENT",
    "LLM_BASE_URL",
    "LLM_API_KEY",
    "LLM_PROJECT_ID",
    "LLM_PROJECT_HEADER",
    "LLM_API_VERSION",
    "LLM_MODEL",
    "LLM_TIMEOUT",
    "LLM_VERIFY_SSL",
    "LLM_ENABLE_THINKING",
)
_EXPORT_HEADER = (
    "# LLM Test Advisor 연결 설정. API 키가 들어 있으니 회사 안에서만 주고받습니다.\n"
    "# 설정 화면의 '파일에서 가져오기'로 넣습니다.\n"
)


def connection_to_env_text(connection: Connection) -> str:
    """연결 하나를 .env 형식 글로 쓴다. 값을 큰따옴표로 감싸 공백·#·따옴표도 그대로 돌아온다."""
    thinking = connection.enable_thinking
    values = (
        connection.client_kind,
        connection.base_url,
        connection.api_key,
        connection.project_id,
        connection.project_header,
        connection.api_version,
        connection.model,
        str(connection.timeout),
        str(connection.verify_ssl).lower(),
        "" if thinking is None else str(thinking).lower(),
    )
    pairs = zip(_CONNECTION_KEYS, values, strict=True)
    lines = (f"{key}={_quoted(value)}" for key, value in pairs)
    return _EXPORT_HEADER + "\n".join(lines) + "\n"


def _quoted(value: str) -> str:
    """dotenv 큰따옴표 값. 그 안에서는 \\ 뒤 글자가 풀리므로 \\와 \"를 먼저 막는다."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def decode_env_file(data: bytes) -> str:
    """메모장 등에서 저장한 설정 파일을 글로. UTF-8(BOM 포함)을 먼저, 안 되면 CP949로 읽는다."""
    for encoding in ("utf-8-sig", "cp949"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ConfigError("설정 파일을 읽지 못했습니다. 글자로 된 설정 파일인지 확인하세요.")


def connection_from_env_text(text: str, name: str) -> Connection:
    """.env 형식 글에서 연결 하나를 만든다. 검사 규칙은 .env를 읽을 때와 같다."""
    name = name.strip()
    if not name:
        raise ConfigError("연결 이름을 적으세요")
    values = dotenv_values(stream=io.StringIO(text))
    settings = settings_from_env({key: values.get(key) for key in _CONNECTION_KEYS})
    return connection_from_settings(name, settings, read_only=False)


_JSON_KEYS = {f.name for f in fields(Connection)} - {"read_only"}


def _to_json(connection: Connection) -> dict:
    return {k: v for k, v in asdict(connection).items() if k in _JSON_KEYS}


def _from_json(data: dict) -> Connection:
    return Connection(**{k: v for k, v in data.items() if k in _JSON_KEYS})


class ConnectionStore:
    """연결 목록. env 연결(있으면)이 맨 앞에 오고 파일에는 쓰지 않는다."""

    def __init__(self, path: Path, env: Connection | None = None) -> None:
        self._path = path
        self._env = env
        self._lock = threading.Lock()
        self._saved: list[Connection] = []
        self._current_name = ""
        # 기본 연결(env)의 화면 이름과, 그 전에 쓰던 이름들 (예전 작업에 적힌 이름으로도 찾는다)
        self._env_name = ENV_NAME
        self._env_aliases: list[str] = []
        self.error = ""
        self._kept_bad = False
        self._load()
        if self._env is not None and self._env.name != self._env_name:
            self._env = replace(self._env, name=self._env_name)

    def _load(self) -> None:
        if not self._path.is_file():
            return
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            self._saved = [_from_json(item) for item in data.get("connections", [])]
            self._current_name = str(data.get("current", ""))
            self._env_name = str(data.get("env_name") or ENV_NAME)
            self._env_aliases = [str(name) for name in data.get("env_aliases", [])]
        except Exception as exc:  # 종류만 남긴다 (메시지에 경로·값이 있을 수 있음)
            self._saved = []
            self._current_name = ""
            self._env_name = ENV_NAME
            self._env_aliases = []
            self.error = type(exc).__name__
            # 다음 저장이 원래 파일을 덮어쓰지 않게 옆으로 옮겨 둔다. 못 옮기면 그대로 둔다
            try:
                os.replace(self._path, self._path.with_name(self._path.name + ".bad"))
                self._kept_bad = True
            except OSError:
                pass

    def notice(self) -> str:
        """파일을 읽지 못했으면 안내 한 줄 (오류 종류만, 경로·값 없이). 읽었으면 ""."""
        if not self.error:
            return ""
        kept = f" 원래 파일은 {self._path.name}.bad로 남겨 두었습니다." if self._kept_bad else ""
        return f"연결 설정 파일을 읽지 못했습니다({self.error}).{kept}"

    def _commit(
        self,
        saved: list[Connection],
        current_name: str,
        env_name: str | None = None,
        env_aliases: list[str] | None = None,
    ) -> None:
        """새 상태를 파일에 먼저 쓰고, 성공하면 메모리에 반영한다. 실패는 안내만 남긴다."""
        env_name = env_name or self._env_name
        env_aliases = self._env_aliases if env_aliases is None else env_aliases
        data: dict = {"current": current_name, "connections": [_to_json(c) for c in saved]}
        if env_name != ENV_NAME or env_aliases:  # 바꾼 적이 있을 때만 남긴다
            data["env_name"] = env_name
            data["env_aliases"] = env_aliases
        tmp = self._path.with_name(self._path.name + ".tmp")
        try:
            # 키가 들어 있으므로 만들 때부터 소유자만 읽게 한다 (Windows에서는 mode가 대부분 무시됨)
            self._path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self._path)
        except OSError:
            tmp.unlink(missing_ok=True)
            raise ConfigError(_WRITE_FAILED) from None
        self._saved = saved
        self._current_name = current_name
        self._env_name = env_name
        self._env_aliases = env_aliases
        if self._env is not None and self._env.name != env_name:
            self._env = replace(self._env, name=env_name)

    def _env_names(self) -> set[str]:
        """기본 연결을 가리키는 이름: 지금 이름, 정해진 이름(기본 연결, .env), 그 전에 쓰던 이름."""
        return {self._env_name, ENV_NAME, LEGACY_ENV_NAME, *self._env_aliases}

    def _all(self) -> list[Connection]:
        return ([self._env] if self._env else []) + self._saved

    def _find(self, name: str) -> Connection | None:
        if self._env is not None and name in self._env_names():
            return self._env
        return next((c for c in self._saved if c.name == name), None)

    def _current(self) -> Connection | None:
        return self._find(self._current_name) or next(iter(self._all()), None)

    def list(self) -> list[Connection]:
        with self._lock:
            return self._all()

    def get(self, name: str) -> Connection | None:
        with self._lock:
            return self._find(name)

    def current(self) -> Connection | None:
        with self._lock:
            return self._current()

    def save(self, connection: Connection, original: str | None = None) -> None:
        """추가(original이 None) 또는 수정. 이름이 바뀐 current는 current도 따라간다."""
        with self._lock:
            if original is not None and (found := self._find(original)) and found.read_only:
                raise ConfigError(_ENV_READ_ONLY)
            if connection.name in (ENV_NAME, LEGACY_ENV_NAME):
                raise ConfigError(_ENV_RESERVED)
            if connection.name == self._env_name:
                raise ConfigError(_ENV_TAKEN)
            if any(c.name == connection.name and c.name != original for c in self._all()):
                raise ConfigError("같은 이름의 연결이 있습니다")
            saved = list(self._saved)
            current_name = self._current_name
            if original is None:
                saved.append(connection)
            else:
                index = next((i for i, c in enumerate(saved) if c.name == original), None)
                if index is None:
                    raise ConfigError("없는 연결입니다")
                if self._current() is saved[index]:
                    current_name = connection.name
                saved[index] = connection
            # 기본 연결의 예전 이름은 새 연결이 가져간다. 그 뒤로 그 이름은 새 연결을 가리킨다
            aliases = [a for a in self._env_aliases if a != connection.name]
            self._commit(saved, current_name, env_aliases=aliases)

    def delete(self, name: str) -> None:
        with self._lock:
            target = self._find(name)
            if target is None:
                raise ConfigError("없는 연결입니다")
            if target.read_only:
                raise ConfigError(_ENV_READ_ONLY)
            if target is self._current():
                raise ConfigError("현재 연결은 지울 수 없습니다. 다른 연결을 먼저 고르세요")
            self._commit([c for c in self._saved if c.name != name], self._current_name)

    def select(self, name: str) -> None:
        with self._lock:
            target = self._find(name)
            if target is None:
                raise ConfigError("없는 연결입니다")
            self._commit(self._saved, target.name)

    def rename_default(self, name: str) -> None:
        """기본 연결(.env)의 화면 이름만 바꾼다. 그 전 이름은 별칭으로 남아 예전 작업도 찾는다."""
        name = name.strip()
        with self._lock:
            if self._env is None:
                raise ConfigError("기본 연결이 없습니다. 서버 설정 파일에 연결 값이 있어야 합니다.")
            if not 1 <= len(name) <= 40:
                raise ConfigError("이름은 1~40자로 적으세요.")
            if any(c.name == name for c in self._saved):
                raise ConfigError("같은 이름의 연결이 있습니다")
            old = self._env_name
            aliases = [a for a in self._env_aliases if a != name]
            if old not in (name, ENV_NAME) and old not in aliases:
                aliases.append(old)
            current = self._current_name
            if not current or current in self._env_names():
                current = name
            self._commit(self._saved, current, env_name=name, env_aliases=aliases)


_CHECK_TIMEOUT = 10
_CHECK_KINDS = {
    AUTH_ERROR: "인증 실패",
    PATH_ERROR: "주소·모델 오류",
    NETWORK_ERROR: "연결 실패",
    SSL_ERROR: "TLS·인증서 오류",
}


def check_connection(connection: Connection, base: Settings, make_client=get_client) -> str:
    """짧은 chat 요청 하나로 연결을 확인하고 결과 종류를 글 하나로 돌려준다.

    오류 원문은 돌려주지 않는다 (경로·값이 들어 있을 수 있다). 시간은 10초로 줄인다."""
    try:
        client = make_client(connection.settings(base)).with_options(
            timeout=_CHECK_TIMEOUT, max_retries=0
        )
        result = check_chat(client, connection.model)
    except openai.APITimeoutError:
        return "연결 실패(시간 초과)"
    except openai.APIError as exc:
        return _CHECK_KINDS.get(classify_error(exc)[0], "그 밖의 오류")
    except Exception:
        return "그 밖의 오류"
    return "성공" if result.status == "ok" else "그 밖의 오류"
