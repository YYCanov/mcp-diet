#!/usr/bin/env python3
"""
gen_wrappers.py — из tools_<name>.json генерирует "кодовый SDK":

mcp_sdk/
├── _runtime.py            общий рантайм (одна сессия на сервер)
├── __init__.py
└── <server>/
    ├── config.json        как подключаться (без секретов — только имена env-переменных)
    ├── INDEX.md           одна строка на тул — это ВСЁ, что читает модель по умолчанию
    ├── schemas/<tool>.json полная схема — читается только когда тул реально нужен
    ├── tools.py           типизированные python-функции
    └── __init__.py

Запуск:
  python3 gen_wrappers.py tools_mixpanel.json --out ./mcp_sdk \
      [--header-env "Authorization=MIXPANEL_TOKEN"]

В конце печатает сравнение токенов: прямое подключение vs кодовый SDK.
"""

import argparse
import json
import keyword
import re
import shutil
import sys
from pathlib import Path

TEMPLATE_DIR = Path(__file__).parent / "runtime_template"


def safe_ident(name: str) -> str:
    ident = re.sub(r"[^0-9a-zA-Z_]", "_", name)
    if ident and ident[0].isdigit():
        ident = "_" + ident
    if keyword.iskeyword(ident):
        ident += "_"
    return ident


def py_type(schema: dict) -> str:
    t = schema.get("type")
    return {
        "string": "str", "integer": "int", "number": "float",
        "boolean": "bool", "array": "list", "object": "dict",
    }.get(t, "object" if "properties" in schema else "str")


def first_line(text: str, limit: int = 110) -> str:
    line = (text or "").strip().splitlines()[0] if (text or "").strip() else ""
    return line[: limit - 1] + "…" if len(line) > limit else line


def gen_function(tool: dict, server: str) -> str:
    fname = safe_ident(tool["name"])
    schema = tool.get("inputSchema") or {}
    props = schema.get("properties") or {}
    required = set(schema.get("required") or [])

    req_params, opt_params, mapping = [], [], []
    for pname, pschema in props.items():
        ident = safe_ident(pname)
        hint = py_type(pschema if isinstance(pschema, dict) else {})
        if pname in required:
            req_params.append(f"{ident}: {hint}")
        else:
            opt_params.append(f"{ident}: {hint} = None")
        mapping.append((pname, ident, pname in required))

    sig = ", ".join(req_params + opt_params) or ""
    desc = (tool.get("description") or "").strip() or "(описание отсутствует)"
    desc = desc.replace("\\", "\\\\").replace('"""', "'''")

    lines = [f"def {fname}({sig}):"]
    doc = [f'    """{first_line(desc, 300)}', ""]
    doc.append(f"    Полная схема: schemas/{tool['name']}.json")
    doc.append('    """')
    lines += doc
    lines.append("    args = {}")
    for orig, ident, is_req in mapping:
        if is_req:
            lines.append(f"    args[{orig!r}] = {ident}")
        else:
            lines.append(f"    if {ident} is not None:")
            lines.append(f"        args[{orig!r}] = {ident}")
    lines.append(f"    return call({server!r}, {tool['name']!r}, args)")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tools_json", help="файл от introspect.py")
    ap.add_argument("--out", default="./mcp_sdk", help="куда класть пакет (default ./mcp_sdk)")
    ap.add_argument("--header-env", action="append", default=[],
                    help='для http: "ИмяЗаголовка=ENV_VAR", напр. "Authorization=MY_TOKEN"')
    args = ap.parse_args()

    data = json.loads(Path(args.tools_json).read_text(encoding="utf-8"))
    server = safe_ident(data["server"])
    tools = data["tools"]
    if not tools:
        sys.exit("В JSON нет тулов — сервер пустой или интроспекция не удалась.")

    out = Path(args.out)
    sdir = out / server
    (sdir / "schemas").mkdir(parents=True, exist_ok=True)

    # рантайм и __init__ пакета
    shutil.copy(TEMPLATE_DIR / "_runtime.py", out / "_runtime.py")
    (out / "__init__.py").write_text("", encoding="utf-8")

    # config.json (секреты — только имена env-переменных)
    conn = dict(data["connection"])
    if conn["transport"] == "http":
        headers_env = {}
        for item in args.header_env:
            k, _, v = item.partition("=")
            headers_env[k.strip()] = v.strip()
        if not headers_env and conn.get("headers_keys"):
            print("ВНИМАНИЕ: при интроспекции были заголовки, но --header-env не задан.")
            print("Пример: --header-env \"Authorization=MY_SERVICE_TOKEN\"")
        conn["headers_env"] = headers_env
        conn.pop("headers_keys", None)
    (sdir / "config.json").write_text(
        json.dumps({"connection": conn}, ensure_ascii=False, indent=2), encoding="utf-8")

    # схемы по одной на тул
    for t in tools:
        (sdir / "schemas" / f"{t['name']}.json").write_text(
            json.dumps(t, ensure_ascii=False, indent=2), encoding="utf-8")

    # INDEX.md — прогрессивное раскрытие
    index = [f"# {server}: {len(tools)} тулов", "",
             "Формат: имя_функции — что делает. Полные схемы в schemas/.", ""]
    for t in tools:
        index.append(f"- {safe_ident(t['name'])} — {first_line(t.get('description', ''))}")
    (sdir / "INDEX.md").write_text("\n".join(index) + "\n", encoding="utf-8")

    # tools.py
    body = ['"""Автосгенерировано mcp-diet. Не редактируй руками — перегенерируй."""',
            "from .._runtime import call", ""]
    for t in tools:
        body.append(gen_function(t, server))
        body.append("")
    (sdir / "tools.py").write_text("\n".join(body), encoding="utf-8")
    (sdir / "__init__.py").write_text("from . import tools\n", encoding="utf-8")

    # экономика токенов
    raw = len(json.dumps(tools, ensure_ascii=False)) // 4
    lean = len((sdir / "INDEX.md").read_text(encoding="utf-8")) // 4
    print(f"Готово: {out}/{server}/ — {len(tools)} тулов")
    print()
    print("=== Экономика токенов (грубая оценка, ~4 симв/токен) ===")
    print(f"Прямое подключение MCP: ~{raw:,} токенов схем в КАЖДОМ запросе")
    print(f"Кодовый SDK (INDEX.md): ~{lean:,} токенов, и только когда нужно")
    if raw:
        print(f"Экономия: {100 - lean * 100 // raw}%")
    print()
    print("Дальше: пиши python-скрипты вида")
    print(f"  from mcp_sdk.{server} import tools as {server}")
    print(f"  print({server}.{safe_ident(tools[0]['name'])}(...))")


if __name__ == "__main__":
    main()
