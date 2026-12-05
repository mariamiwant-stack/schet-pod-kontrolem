# FILE: app/api/routes_admin.py
# PURPOSE: Админские маршруты: тенанты, заказы, матчи, tenant-ключи.
# INPUT: tenant_id, admin auth
# OUTPUT: JSON
# DEPENDS: fastapi, app.services.registry, app.config, app.security
# ACCEPTANCE: без admin-токена — 401; ключ показывается один раз.

import json
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse

from app.config import TenantRegistry
from app.domain.errors import ConfigError
from app.llm.tenant import provider_for_tenant
from app.security.auth import (
    hash_key,
    new_csrf_token,
    require_admin,
    require_admin_session,
)
from app.security.crypto import encrypt_secret, mask_secret
from app.settings import get_settings
from app.storage.db import get_connection
from app.storage.repositories import (
    LLMSettingsRepository,
    MatchRepository,
    OrderRepository,
    TenantKeyRepository,
)

router = APIRouter()


@router.get("/admin/tenants")
async def list_tenants(_: str = Depends(require_admin)) -> list[dict]:
    settings = get_settings()
    registry = TenantRegistry(settings.config_dir)
    return [
        {
            "tenant_id": tid,
            **{
                k: v for k, v in tenant.items()
                if k not in ("credentials", "_config_path")
            },
        }
        for tid, tenant in registry.all().items()
    ]


@router.get("/admin/orders")
async def list_orders(
    tenant_id: str,
    _: str = Depends(require_admin),
) -> list[dict]:
    settings = get_settings()
    conn = get_connection(settings.db_path)
    try:
        orders = OrderRepository(conn).list_by_tenant(tenant_id)
        return [
            {
                "order_id": o.order_id, "client": o.client, "amount": o.amount,
                "status": o.status.value, "invoice_id": o.invoice_id,
            }
            for o in orders
        ]
    finally:
        conn.close()


@router.get("/admin/matches")
async def list_matches(
    tenant_id: str | None = None,
    _: str = Depends(require_admin),
) -> list[dict]:
    settings = get_settings()
    conn = get_connection(settings.db_path)
    try:
        return MatchRepository(conn).list_all(tenant_id)
    finally:
        conn.close()


@router.post("/admin/tenants/{tenant_id}/keys")
async def create_tenant_key(
    tenant_id: str,
    _: str = Depends(require_admin),
) -> dict:
    settings = get_settings()
    try:
        TenantRegistry(settings.config_dir).get(tenant_id)
    except ConfigError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    token = "sk_tenant_" + secrets.token_urlsafe(32)
    conn = get_connection(settings.db_path)
    try:
        key_id = TenantKeyRepository(conn).create(
            tenant_id, hash_key(token), token[:12]
        )
    finally:
        conn.close()
    return {
        "ok": True,
        "id": key_id,
        "key": token,
        "prefix": token[:12],
        "note": "Ключ показывается один раз. Сохраните его.",
    }


@router.get("/admin/tenants/{tenant_id}/keys")
async def list_tenant_keys(
    tenant_id: str,
    _: str = Depends(require_admin),
) -> list[dict]:
    settings = get_settings()
    conn = get_connection(settings.db_path)
    try:
        return TenantKeyRepository(conn).list_for_tenant(tenant_id)
    finally:
        conn.close()


@router.delete("/admin/tenants/{tenant_id}/keys/{key_id}")
async def revoke_tenant_key(
    tenant_id: str,
    key_id: str,
    _: str = Depends(require_admin),
) -> dict:
    settings = get_settings()
    conn = get_connection(settings.db_path)
    try:
        ok = TenantKeyRepository(conn).revoke(tenant_id, key_id)
    finally:
        conn.close()
    if not ok:
        raise HTTPException(status_code=404, detail="Ключ не найден")
    return {"ok": True}


@router.get("/admin/tenants/{tenant_id}/llm")
async def get_llm_settings(
    tenant_id: str, _: str = Depends(require_admin)
) -> dict:
    settings = get_settings()
    conn = get_connection(settings.db_path)
    try:
        row = LLMSettingsRepository(conn).get(tenant_id)
        if not row:
            return {"configured": False}
        return {
            "configured": True,
            "provider": row["provider"],
            "base_url": row["base_url"],
            "model": row["model"],
            "key_last4": row["key_last4"],
            "status": row["status"],
            "extra": json.loads(row["extra_json"] or "{}"),
            "updated_at": row["updated_at"],
        }
    finally:
        conn.close()


@router.put("/admin/tenants/{tenant_id}/llm")
async def put_llm_settings(
    tenant_id: str, request: Request, _: str = Depends(require_admin)
) -> dict:
    body = await request.json()
    provider = str(body.get("provider", "")).lower()
    api_key = str(body.get("api_key", ""))
    allowed = {"openai_compatible", "deepseek", "gigachat", "yandexgpt", "anthropic", "custom"}
    if provider not in allowed:
        raise HTTPException(status_code=400, detail="Неизвестный провайдер")
    if not api_key:
        raise HTTPException(status_code=400, detail="api_key обязателен")
    settings = get_settings()
    try:
        encrypted = encrypt_secret(api_key, settings.app_encryption_key)
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    extra = body.get("extra") or {}
    conn = get_connection(settings.db_path)
    try:
        LLMSettingsRepository(conn).upsert(
            tenant_id,
            provider,
            body.get("base_url") or None,
            body.get("model") or None,
            encrypted,
            mask_secret(api_key),
            json.dumps(extra, ensure_ascii=False),
        )
    finally:
        conn.close()
    return {"ok": True, "provider": provider, "key_last4": mask_secret(api_key)}


@router.post("/admin/tenants/{tenant_id}/llm/test")
async def test_llm_settings(
    tenant_id: str, _: str = Depends(require_admin)
) -> dict:
    settings = get_settings()
    conn = get_connection(settings.db_path)
    try:
        row = LLMSettingsRepository(conn).get(tenant_id)
        if not row:
            raise HTTPException(status_code=404, detail="LLM не настроен")
        provider, model = provider_for_tenant(settings, conn, tenant_id)
        ok = await provider.healthcheck(model)
        LLMSettingsRepository(conn).upsert(
            tenant_id, row["provider"], row["base_url"], row["model"],
            row["encrypted_api_key"], row["key_last4"], row["extra_json"],
            status="ok" if ok else "error",
        )
        return {"ok": ok}
    finally:
        conn.close()


@router.delete("/admin/tenants/{tenant_id}/llm")
async def delete_llm_settings(
    tenant_id: str, _: str = Depends(require_admin)
) -> dict:
    settings = get_settings()
    conn = get_connection(settings.db_path)
    try:
        LLMSettingsRepository(conn).delete(tenant_id)
    finally:
        conn.close()
    return {"ok": True}


SETTINGS_HTML = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><title>LLM тенанта</title>
<style>body{font:15px system-ui;max-width:720px;margin:40px auto;padding:0 20px}
label{display:block;margin:10px 0 4px}input,select,textarea{width:100%;padding:8px;box-sizing:border-box}
button{margin:10px 8px 0 0;padding:8px 14px}pre{background:#f2f5f9;padding:12px;white-space:pre-wrap}</style></head>
<body><h1>LLM тенанта</h1>
<label>Тенант</label><select id="tenant"><option>romashka</option><option>sfera</option></select>
<label>Провайдер</label><select id="provider">
<option>openai_compatible</option><option>deepseek</option><option>gigachat</option>
<option>yandexgpt</option><option>anthropic</option><option>custom</option></select>
<label>Base URL</label><input id="base_url" placeholder="https://api.deepseek.com">
<label>Модель</label><input id="model" placeholder="deepseek-chat">
<label>API-ключ (показывается только при вводе)</label><input id="api_key" type="password">
<label>Extra JSON (folder_id, scope, class_path)</label><textarea id="extra" rows="3">{}</textarea>
<button onclick="save()">Сохранить</button>
<button onclick="test()">Проверить</button>
<button onclick="del()">Удалить</button>
<pre id="out"></pre>
<script>
const csrf='__CSRF__';
const t=()=>document.getElementById('tenant').value;
async function call(path, opts={}){
  const r=await fetch(path,{...opts,headers:{...(opts.headers||{}),'X-CSRF-Token':csrf}});
  const text=await r.text(); try{return JSON.parse(text)}catch{return {ok:false,error:text}}
}
async function load(){
  const d=await call('/admin/tenants/'+t()+'/llm');
  if(d.configured){
    document.getElementById('provider').value=d.provider;
    document.getElementById('base_url').value=d.base_url||'';
    document.getElementById('model').value=d.model||'';
    document.getElementById('extra').value=JSON.stringify(d.extra||{},null,2);
  }
  document.getElementById('out').textContent=JSON.stringify(d,null,2);
}
async function save(){
  let extra={}; try{extra=JSON.parse(document.getElementById('extra').value||'{}')}catch(e){}
  const d=await call('/admin/tenants/'+t()+'/llm',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({
    provider:document.getElementById('provider').value,
    base_url:document.getElementById('base_url').value,
    model:document.getElementById('model').value,
    api_key:document.getElementById('api_key').value,
    extra
  })});
  document.getElementById('out').textContent=JSON.stringify(d,null,2);
}
async function test(){
  const d=await call('/admin/tenants/'+t()+'/llm/test',{method:'POST'});
  document.getElementById('out').textContent=JSON.stringify(d,null,2);
}
async function del(){
  const d=await call('/admin/tenants/'+t()+'/llm',{method:'DELETE'});
  document.getElementById('out').textContent=JSON.stringify(d,null,2);
}
document.getElementById('tenant').onchange=load;
load();
</script></body></html>"""


@router.get("/settings/llm", response_class=HTMLResponse, response_model=None)
async def llm_settings_page(
    request: Request, _: str = Depends(require_admin_session)
) -> HTMLResponse:
    csrf = request.session.get("csrf") or new_csrf_token()
    request.session["csrf"] = csrf
    return HTMLResponse(SETTINGS_HTML.replace("__CSRF__", csrf))
