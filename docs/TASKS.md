# Instapaper MCP — Tareas de implementación

## Contexto

Servidor MCP local en Python con **FastMCP** y transporte **stdio** que expone dos tools sobre la cuenta de Instapaper del usuario:

1. Listar los artículos pendientes de leer.
2. Añadir un artículo nuevo.

Nada más: sin tags, sin carpetas, sin archivar, sin highlights.

### Datos de la API (Instapaper API v2)

- Base URL: `https://www.instapaper.com/api/2`
- Auth: cabecera `Authorization: Bearer <INSTAPAPER_ACCESS_TOKEN>` (personal access token generado en https://www.instapaper.com/developers/applications).
- SDK oficial de Python: paquete `instapaper-api` (import `from instapaper import Instapaper`). Repo: https://github.com/Instapaper/instapaper-api-python
- Spec OpenAPI: https://www.instapaper.com/api/2/openapi.json

**Listar pendientes — `GET /bookmarks`**
- Sin `section` → por defecto `home` (= artículos sin leer).
- `limit`: entero, por defecto 25, mín. 1, máx. 500.
- `offset`: entero, por defecto 0.
- Respuesta: `{ "bookmarks": [Bookmark], "total": int }`.
- Campos útiles de `Bookmark`: `id`, `url`, `title`, `description`, `progress.percentage` (0.0–1.0), `time`. `url`, `title` y `description` pueden ser `null`.

**Añadir — `POST /bookmarks`** (JSON)
- Cuerpo mínimo: `{ "url": "https://..." }`. `title` opcional (si no se envía, Instapaper lo busca y la respuesta tarda más).
- Respuesta 200: el `Bookmark` creado.
- Una URL ya guardada NO crea duplicado: se actualiza la existente y sube arriba de la lista.

**Errores**: cuerpo `{ "error": { "code": int, "message": str } }`. No hacer match sobre `message` (puede cambiar).
- 400 argumento inválido · 401 token inválido · 403 aplicación suspendida o no aprobada · 429 límite de peticiones (reintentar más tarde) · 500 error inesperado.

### Restricciones generales

- Python ≥ 3.11, gestionado con `uv`.
- **Nunca escribir en stdout** (es el canal del protocolo MCP con stdio). Ningún `print()`; logs con `logging` a stderr.
- El token nunca se escribe en logs, mensajes de error ni en el repositorio.
- Type hints en todo y docstrings claras en las tools (es lo que lee el modelo para decidir cómo usarlas).

---

## Tarea 1 — Montar el proyecto

- `uv init --package instapaper-mcp`.
- Dependencias: `fastmcp`, `instapaper-api`.
- Dependencias de desarrollo: `pytest`, `ruff`.
- Estructura:
  ```
  src/instapaper_mcp/__init__.py
  src/instapaper_mcp/server.py
  tests/
  .env.example        # INSTAPAPER_ACCESS_TOKEN=
  .gitignore          # incluye .env
  README.md
  ```

**Hecho cuando:** `uv run python -c "import fastmcp, instapaper"` funciona y `uv run ruff check` pasa.

## Tarea 2 — Configuración y cliente

- Leer `INSTAPAPER_ACCESS_TOKEN` de las variables de entorno al arrancar.
- Si falta o está vacía: terminar con un mensaje claro en stderr (p. ej. «Falta INSTAPAPER_ACCESS_TOKEN; genera uno en instapaper.com/developers/applications») y código de salida distinto de 0.
- Crear una única instancia `Instapaper(token)` reutilizada por las tools.
- Crear `mcp = FastMCP("instapaper")` en `server.py` y un `main()` que llame a `mcp.run()` (stdio).
- Exponer `main` como script en `pyproject.toml` (`instapaper-mcp = "instapaper_mcp.server:main"`).

**Hecho cuando:** arrancar sin token da el error legible, sin traceback.

## Tarea 3 — Tool `list_unread_articles`

- Firma: `list_unread_articles(limit: int = 25, offset: int = 0) -> dict`.
- Validar `1 <= limit <= 500` y `offset >= 0`.
- Llamar a la API sin `section` (sección `home`).
- Devolver una forma compacta para no gastar contexto:
  ```json
  {
    "total": 42,
    "articles": [
      {"id": 1, "title": "...", "url": "...", "description": "...", "progress": 0.3}
    ]
  }
  ```
- Docstring: explicar que devuelve los artículos pendientes de leer, paginados, y cómo usar `offset` para pedir más.

**Hecho cuando:** devuelve la forma anterior y gestiona campos `null` sin romper.

## Tarea 4 — Tool `add_article`

- Firma: `add_article(url: str, title: str | None = None) -> dict`.
- Validar que `url` empieza por `http://` o `https://`; si no, `ToolError` con mensaje claro.
- Llamar a `POST /bookmarks` con `url` y, si viene, `title`.
- Devolver el artículo con la misma forma compacta que en la tarea 3.
- Docstring: mencionar que si la URL ya existe no se duplica, se mueve arriba.

**Hecho cuando:** añadir dos veces la misma URL no da error y devuelve el mismo `id`.

## Tarea 5 — Gestión de errores

- Capturar las excepciones del SDK (o los códigos HTTP) y convertirlas en `fastmcp.exceptions.ToolError` con mensajes útiles para el modelo:
  - 401 → «Token de Instapaper inválido o revocado.»
  - 403 → «La aplicación de Instapaper está suspendida o no aprobada.»
  - 429 → «Límite de peticiones de Instapaper alcanzado; inténtalo más tarde.»
  - 400 → «Petición inválida: <detalle sin datos sensibles>.»
  - 500 / errores de red → «Error temporal de Instapaper; inténtalo de nuevo.»
- Registrar el error en stderr con `logging` (sin el token).

**Hecho cuando:** no hay ningún `print()` en el código y cada código de error tiene su mensaje.

## Tarea 6 — Tests

- Mockear el cliente de Instapaper (sin red).
- Probar las tools a través del cliente en memoria de FastMCP (`from fastmcp import Client`; `async with Client(mcp) as c: await c.call_tool(...)`).
- Casos mínimos:
  - listar: caso feliz, lista vacía, campos `null`, `limit` fuera de rango.
  - añadir: caso feliz, con y sin `title`, URL inválida.
  - errores: 401, 403, 429, 500.
  - arranque sin token.

**Hecho cuando:** `uv run pytest` pasa sin conexión a internet.

## Tarea 7 — Prueba real, instalación y README

- Probar contra la cuenta real con `fastmcp dev src/instapaper_mcp/server.py` (MCP Inspector, transporte STDIO).
- Instalar en Claude Code:
  `fastmcp install claude-code src/instapaper_mcp/server.py --env-file .env`
  (alternativa Claude Desktop: `fastmcp install claude-desktop ... --env-file .env`).
- README con: qué hace, cómo generar el token, cómo instalar, cómo ejecutar tests, y aviso de que el token queda en la configuración del cliente.

**Hecho cuando:** en Claude Code, «¿qué tengo pendiente en Instapaper?» devuelve la lista y «guarda https://example.com en Instapaper» lo añade.

## Tarea 8 (opcional) — Token en el Llavero de macOS

- Añadir dependencia `keyring`.
- Si `INSTAPAPER_ACCESS_TOKEN` no está definida, buscar `keyring.get_password("instapaper-mcp", "token")`.
- Documentar en el README cómo guardarlo: `uv run python -c "import keyring; keyring.set_password('instapaper-mcp', 'token', 'TU_TOKEN')"`.

**Hecho cuando:** el servidor arranca sin `.env` si el token está en el Llavero.

---

## Paso manual previo (lo hace el usuario)

Generar el personal access token en https://www.instapaper.com/developers/applications → «Generate access token». Solo se muestra una vez: guardarlo en `.env` (o en el Llavero) al momento.
