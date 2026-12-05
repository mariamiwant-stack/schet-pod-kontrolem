"""Вход/выход администратора: токен + подписанная сессия + CSRF."""

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.security.auth import compare, new_csrf_token
from app.security.rate_limit import rate_limit
from app.settings import get_settings

router = APIRouter()

LOGIN_HTML = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><title>Вход</title>
<style>body{font:16px system-ui;max-width:420px;margin:80px auto;padding:0 20px}
input,button{font:inherit;padding:10px;width:100%;box-sizing:border-box;margin:8px 0}
button{background:#0070f0;color:#fff;border:0;border-radius:8px}
.err{color:#b00020}</style></head><body>
<h1>Счёт под контролем</h1>
<p>Вход администратора</p>
<form method="post" action="/login">
  <input type="password" name="token" placeholder="ADMIN_API_TOKEN" autofocus>
  <button type="submit">Войти</button>
</form>
<p class="err">__ERROR__</p>
</body></html>"""


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request) -> Response:
    if getattr(request, "session", {}).get("admin"):
        return RedirectResponse("/demo", status_code=303)
    return HTMLResponse(LOGIN_HTML.replace("__ERROR__", ""))


@router.post("/login", response_model=None)
async def login(
    request: Request,
    token: str = Form(""),
    _: None = Depends(rate_limit),
) -> HTMLResponse | RedirectResponse:
    settings = get_settings()
    if not compare(token, settings.admin_api_token):
        return HTMLResponse(
            LOGIN_HTML.replace("__ERROR__", "Неверный токен"),
            status_code=401,
        )
    request.session["admin"] = True
    request.session["csrf"] = new_csrf_token()
    return RedirectResponse("/demo", status_code=303)


@router.post("/logout")
async def logout(request: Request) -> RedirectResponse:
    request.session.clear()
    return RedirectResponse("/login", status_code=303)
