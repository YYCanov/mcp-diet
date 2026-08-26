# Пример выхода билдера

Сгенерировано одной командой из тестового сервера `@modelcontextprotocol/server-everything`
(13 тулов). Посмотри структуру `mcp_sdk/everything/` — так же будет выглядеть твой
Mixpanel/GitHub/Supabase после конвертации.

Проверка (нужен node):
```bash
pip install mcp
python3 -c "from mcp_sdk.everything import tools as ev; print(ev.echo(message='работает'))"
```
