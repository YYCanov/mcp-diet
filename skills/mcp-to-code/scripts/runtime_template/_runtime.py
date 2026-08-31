"""
_runtime.py — общий рантайм для сгенерированных обёрток (не редактируется руками).

Держит ОДНУ живую сессию на сервер в рамках одного запуска скрипта:
десять вызовов тулов = одно подключение, промежуточные данные остаются в коде.

Секреты берутся из переменных окружения (см. connection.headers_env в config.json).

ПОЧЕМУ ЗДЕСЬ ПОТОК И ОЧЕРЕДЬ, А НЕ ПРОСТО run_until_complete
------------------------------------------------------------
Наивная схема «войти в контекст один раз, потом дёргать loop.run_until_complete
на каждый вызов» работает со stdio, но ломается на Streamable HTTP: транспорт
поднимает внутри task group anyio, а её cancel scope привязан к КОНКРЕТНОЙ
задаче. Вход в контекст в одной задаче и выход в другой даёт
"CancelledError: Cancelled via cancel scope" на первом же вызове тула.

Поэтому: один вечный цикл в демон-потоке, на каждый сервер — одна задача-воркер,
которая входит в контекст, живёт в нём и обслуживает вызовы из очереди. Контекст
открывается и закрывается внутри одной задачи, cancel scope не пересекает границ.
"""

import asyncio
import atexit
import concurrent.futures
import json
import os
import shlex
import threading
from contextlib import asynccontextmanager
from pathlib import Path

_PKG_DIR = Path(__file__).parent

_LOOP = None
_THREAD = None
_WORKERS = {}          # server -> asyncio.Queue
_LOCK = threading.Lock()


def _load_config(server: str) -> dict:
    cfg_path = _PKG_DIR / server / "config.json"
    if not cfg_path.exists():
        raise FileNotFoundError(
            f"Нет {cfg_path}. Сервер '{server}' ещё не сгенерирован? "
            f"Запусти билдер (см. SKILL.md mcp-to-code)."
        )
    return json.loads(cfg_path.read_text(encoding="utf-8"))


@asynccontextmanager
async def _open_session(server: str):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from mcp.client import streamable_http as _sh

    conn = _load_config(server)["connection"]

    if conn["transport"] == "stdio":
        parts = shlex.split(conn["command"])
        params = StdioServerParameters(command=parts[0], args=parts[1:], env=dict(os.environ))
        transport = stdio_client(params)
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
        # Совместимость версий mcp: до 2.x заголовки принимал сам клиент, в 2.x
        # функцию переименовали и заголовки переехали в http_client.
        if hasattr(_sh, "streamablehttp_client"):
            transport = _sh.streamablehttp_client(conn["url"], headers=headers or None)
        else:
            http_client = _sh.create_mcp_http_client(headers=headers or None)
            transport = _sh.streamable_http_client(conn["url"], http_client=http_client)

    async with transport as streams:
        async with ClientSession(streams[0], streams[1]) as session:
            await session.initialize()
            yield session


async def _worker(server: str, queue: "asyncio.Queue", ready: concurrent.futures.Future):
    """Владеет сессией сервера и обслуживает вызовы из очереди."""
    try:
        async with _open_session(server) as session:
            if not ready.done():
                ready.set_result(True)
            while True:
                item = await queue.get()
                if item is None:
                    break
                tool, arguments, fut = item
                try:
                    fut.set_result(await session.call_tool(tool, arguments or {}))
                except BaseException as exc:  # noqa: BLE001 — пробрасываем вызывающему
                    fut.set_exception(exc)
    except BaseException as exc:  # noqa: BLE001
        if not ready.done():
            ready.set_exception(exc)


def _ensure_loop():
    global _LOOP, _THREAD
    with _LOCK:
        if _LOOP is None:
            _LOOP = asyncio.new_event_loop()
            _THREAD = threading.Thread(target=_LOOP.run_forever, daemon=True,
                                       name="mcp-sdk-runtime")
            _THREAD.start()
    return _LOOP


def _queue_for(server: str) -> "asyncio.Queue":
    loop = _ensure_loop()
    with _LOCK:
        queue = _WORKERS.get(server)
        if queue is not None:
            return queue
        queue = asyncio.Queue()
        _WORKERS[server] = queue

    ready: concurrent.futures.Future = concurrent.futures.Future()
    asyncio.run_coroutine_threadsafe(_worker(server, queue, ready), loop)
    ready.result()  # ошибка подключения всплывёт здесь, а не на первом вызове
    return queue


def call(server: str, tool: str, arguments: dict | None = None):
    """Синхронный вызов MCP-тула. Возвращает распарсенный результат."""
    loop = _ensure_loop()
    queue = _queue_for(server)

    fut: concurrent.futures.Future = concurrent.futures.Future()
    loop.call_soon_threadsafe(queue.put_nowait, (tool, arguments, fut))
    result = fut.result()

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


def close():
    """Best-effort закрытие сессий при выходе. Ошибки глушим: дочерние
    процессы stdio-серверов умрут вместе с интерпретатором."""
    global _LOOP, _THREAD
    try:
        if _LOOP is not None:
            for queue in list(_WORKERS.values()):
                _LOOP.call_soon_threadsafe(queue.put_nowait, None)
            _LOOP.call_soon_threadsafe(_LOOP.stop)
            if _THREAD is not None:
                _THREAD.join(timeout=5)
    except BaseException:
        pass
    _WORKERS.clear()
    _LOOP = None
    _THREAD = None


atexit.register(close)
