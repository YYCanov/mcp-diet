"""
_runtime.py — общий рантайм для сгенерированных обёрток (не редактируется руками).

Держит ОДНУ живую сессию на сервер в рамках одного запуска скрипта:
десять вызовов тулов = одно подключение, промежуточные данные остаются в коде.

Секреты берутся из переменных окружения (см. connection.headers_env в config.json).
"""

import asyncio
import json
import os
import shlex
from pathlib import Path

_SESSIONS = {}
_STACK = None
_LOOP = None

_PKG_DIR = Path(__file__).parent


def _load_config(server: str) -> dict:
    cfg_path = _PKG_DIR / server / "config.json"
    if not cfg_path.exists():
        raise FileNotFoundError(
            f"Нет {cfg_path}. Сервер '{server}' ещё не сгенерирован? "
            f"Запусти билдер (см. SKILL.md mcp-to-code)."
        )
    return json.loads(cfg_path.read_text(encoding="utf-8"))


async def _get_session(server: str):
    global _STACK
    if server in _SESSIONS:
        return _SESSIONS[server]

    from contextlib import AsyncExitStack
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    try:
        from mcp.client.streamable_http import streamablehttp_client
    except ImportError:  # новые версии mcp переименовали клиент
        from mcp.client.streamable_http import streamable_http_client as streamablehttp_client

    if _STACK is None:
        _STACK = AsyncExitStack()

    cfg = _load_config(server)
    conn = cfg["connection"]

    if conn["transport"] == "stdio":
        parts = shlex.split(conn["command"])
        env = dict(os.environ)
        params = StdioServerParameters(command=parts[0], args=parts[1:], env=env)
        read, write = await _STACK.enter_async_context(stdio_client(params))
    else:
        headers = {}
        for key, env_var in conn.get("headers_env", {}).items():
            val = os.environ.get(env_var, "")
            if not val:
                raise RuntimeError(
                    f"Переменная окружения {env_var} пуста — нужна для заголовка '{key}' "
                    f"сервера '{server}'. export {env_var}=... и запусти снова."
                )
            headers[key] = val
        read, write, _ = await _STACK.enter_async_context(
            streamablehttp_client(conn["url"], headers=headers or None)
        )

    session = await _STACK.enter_async_context(ClientSession(read, write))
    await session.initialize()
    _SESSIONS[server] = session
    return session


def _ensure_loop():
    global _LOOP
    if _LOOP is None:
        _LOOP = asyncio.new_event_loop()
    return _LOOP


def call(server: str, tool: str, arguments: dict | None = None):
    """Синхронный вызов MCP-тула. Возвращает распарсенный результат."""
    loop = _ensure_loop()

    async def _run():
        session = await _get_session(server)
        result = await session.call_tool(tool, arguments or {})
        out = []
        for block in result.content:
            if getattr(block, "type", None) == "text":
                text = block.text
                try:
                    out.append(json.loads(text))
                except (json.JSONDecodeError, TypeError):
                    out.append(text)
            else:
                out.append(repr(block))
        if getattr(result, "isError", False):
            raise RuntimeError(f"{server}.{tool} вернул ошибку: {out}")
        return out[0] if len(out) == 1 else out

    return loop.run_until_complete(_run())


def close():
    """Best-effort закрытие сессий при выходе. Ошибки глушим:
    дочерние процессы stdio-серверов умрут вместе с интерпретатором."""
    global _STACK, _SESSIONS
    try:
        if _STACK is not None and _LOOP is not None:
            _LOOP.run_until_complete(_STACK.aclose())
    except BaseException:
        pass
    _STACK = None
    _SESSIONS = {}


import atexit  # noqa: E402
atexit.register(close)
