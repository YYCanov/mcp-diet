#!/usr/bin/env python3
"""
introspect.py — подключается к MCP-серверу и выгружает схемы всех тулов в JSON.

Примеры:
  # stdio-сервер (локальная команда)
  python3 introspect.py --name playwright --cmd "npx -y @playwright/mcp@latest"

  # удалённый сервер с OAuth — через mcp-remote (откроет браузер для логина)
  python3 introspect.py --name mixpanel --cmd "npx -y mcp-remote https://mcp.mixpanel.com/mcp"

  # удалённый Streamable HTTP с токеном
  python3 introspect.py --name myserver --url https://example.com/mcp \
      --header "Authorization: Bearer $MY_TOKEN"

Результат: tools_<name>.json рядом с местом запуска (или --out путь).
"""

import argparse
import asyncio
import json
import shlex
import sys


async def introspect_stdio(cmd: str):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    parts = shlex.split(cmd)
    params = StdioServerParameters(command=parts[0], args=parts[1:])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.list_tools()
            return result.tools


async def introspect_http(url: str, headers: dict):
    from mcp import ClientSession
    try:
        from mcp.client.streamable_http import streamablehttp_client
    except ImportError:  # новые версии mcp переименовали клиент
        from mcp.client.streamable_http import streamable_http_client as streamablehttp_client

    async with streamablehttp_client(url, headers=headers or None) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.list_tools()
            return result.tools


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True, help="короткое имя сервера (mixpanel, github...)")
    ap.add_argument("--cmd", help="команда запуска stdio-сервера, в кавычках")
    ap.add_argument("--url", help="URL Streamable HTTP эндпоинта")
    ap.add_argument("--header", action="append", default=[],
                    help='HTTP-заголовок, можно несколько: --header "Authorization: Bearer X"')
    ap.add_argument("--out", help="куда сохранить JSON (по умолчанию tools_<name>.json)")
    ap.add_argument("--timeout", type=int, default=120, help="таймаут в секундах")
    args = ap.parse_args()

    if not args.cmd and not args.url:
        sys.exit("Нужен --cmd или --url. Смотри примеры в шапке файла.")

    headers = {}
    for h in args.header:
        k, _, v = h.partition(":")
        headers[k.strip()] = v.strip()

    async def run():
        if args.cmd:
            return await introspect_stdio(args.cmd)
        return await introspect_http(args.url, headers)

    try:
        tools = asyncio.run(asyncio.wait_for(run(), timeout=args.timeout))
    except asyncio.TimeoutError:
        sys.exit(
            f"Таймаут {args.timeout}с. Если это OAuth-сервер через mcp-remote — "
            "нужно успеть залогиниться в браузере. В среде без браузера (Cowork) "
            "используй вариант с токеном (--url + --header), см. README раздел 'Авторизация'."
        )
    except Exception as e:
        sys.exit(f"Не удалось подключиться: {type(e).__name__}: {e}\n"
                 "Чек-лист: команда/URL верные? токен не протух? node установлен (для npx)?")

    dump = {
        "server": args.name,
        "connection": (
            {"transport": "stdio", "command": args.cmd}
            if args.cmd else
            {"transport": "http", "url": args.url,
             "headers_keys": list(headers.keys())}  # сами значения токенов НЕ сохраняем
        ),
        "tools": [
            {
                "name": t.name,
                "description": t.description or "",
                "inputSchema": getattr(t, "inputSchema", None) or getattr(t, "input_schema", None) or {},
            }
            for t in tools
        ],
    }

    out = args.out or f"tools_{args.name}.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(dump, f, ensure_ascii=False, indent=2)

    raw_tokens = len(json.dumps(dump["tools"], ensure_ascii=False)) // 4
    print(f"OK: {len(dump['tools'])} тулов -> {out}")
    print(f"Оценка веса схем в контексте при прямом подключении: ~{raw_tokens:,} токенов НА КАЖДЫЙ запрос")


if __name__ == "__main__":
    main()
