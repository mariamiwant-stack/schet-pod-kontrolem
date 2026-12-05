# FILE: app/api/routes_demo.py
# PURPOSE: Демо-страница и API: текст → счёт, состояние реестра, синхронизация.
# INPUT: JSON-запросы
# OUTPUT: HTML и JSON
# DEPENDS: fastapi, app.services.demo, app.mcp.client, app.llm.provider
# ACCEPTANCE: /demo открывается, /demo/create создаёт счёт, /demo/state отдаёт реестр
# TODO-VERIFY: нет — проверено на тестовом магазине

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.config import TenantRegistry
from app.domain.errors import ConfigError
from app.domain.labels import match_decision_label
from app.llm.tenant import provider_for_tenant
from app.mcp.client import MCPClient
from app.security.auth import new_csrf_token, require_admin
from app.services.demo import (
    create_invoice_from_text,
    invoice_dict,
    order_dict,
    payment_dict,
    sync_payments,
)
from app.settings import get_settings
from app.storage.db import get_connection
from app.storage.repositories import (
    InvoiceRepository,
    MatchRepository,
    OrderRepository,
    PaymentRepository,
)

router = APIRouter()

DEMO_HTML = """<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Счёт под контролем</title>
<style>
:root{--bg:#f6f8fb;--card:#fff;--ink:#0a2540;--muted:#5b6b7f;--accent:#0070f0;--line:#e3e9f2}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif}
.wrap{max-width:1100px;margin:0 auto;padding:28px 20px 60px}
h1{font-size:28px;margin:0 0 4px}
h3{margin:0 0 10px;font-size:16px}
.sub{color:var(--muted);margin:0 0 22px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px;margin:0 0 16px;box-shadow:0 1px 2px rgba(10,37,64,.04)}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
select,textarea,button{font:inherit}
select,textarea{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:#fff;color:var(--ink)}
textarea{width:100%;min-height:84px;resize:vertical;margin-top:10px}
button{border:0;border-radius:10px;padding:10px 16px;background:var(--accent);color:#fff;cursor:pointer;font-weight:600}
button.secondary{background:#eaf2ff;color:#0057c2}
button.ghost{background:#fff;border:1px solid var(--line);color:var(--ink)}
button:disabled{opacity:.6;cursor:wait}
pre{background:#0a2540;color:#dbe7ff;border-radius:10px;padding:14px;overflow:auto;max-height:280px;font-size:13px;margin:0}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:8px 6px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:600}
.grid{display:grid;grid-template-columns:1fr;gap:16px}
@media(min-width:900px){.grid{grid-template-columns:1fr 1fr}}
.badge{display:inline-block;padding:2px 8px;border-radius:999px;background:#eef4ff;color:#0057c2;font-size:12px}
.muted{color:var(--muted)}
a{color:var(--accent)}
</style>
</head>
<body>
<div class="wrap">
<h1>Счёт под контролем</h1>
<p class="sub">Агент дебиторки B2B на MCP ЮKassa. Текст → счёт → оплата → сверка.</p>

<div class="card">
  <div class="row">
    <select id="tenant">
      <option value="romashka">Ромашка (тенант A)</option>
      <option value="sfera">Сфера (тенант B)</option>
    </select>
    <span class="badge" id="status">готов</span>
  </div>
  <div class="muted" id="tenantNote" style="margin-top:8px;font-size:13px"></div>
  <div class="row" style="margin-top:10px">
    <label class="muted" for="recipient">Получатель (если клиент — тенант):</label>
    <select id="recipient">
      <option value="">— не указан —</option>
      <option value="romashka">Ромашка</option>
      <option value="sfera">Сфера</option>
    </select>
  </div>
  <textarea id="text">Выставь счёт Ромашке на 40 000 за декабрь, срок 10 дней</textarea>
  <div class="row" style="margin-top:10px">
    <button id="create">Создать счёт</button>
    <button id="sync" class="secondary">Синхронизировать платежи</button>
    <button id="tools" class="ghost">Показать инструменты MCP</button>
  </div>
</div>

<div class="card"><pre id="out">Готово к демо. Нажмите «Создать счёт».</pre></div>

<div class="grid">
  <div class="card"><h3>Заказы</h3><table id="orders"></table></div>
  <div class="card"><h3>Счета</h3><table id="invoices"></table></div>
</div>
<div class="card"><h3>Входящие счета</h3><div class="muted" style="margin-bottom:8px">Счета других тенантов, выставленные на имя этого тенанта. Демо-поиск по имени клиента.</div><table id="incoming"></table></div>
<div class="card"><h3>Сопоставления</h3><table id="matches"></table></div>
</div>
<script>
const $ = (id) => document.getElementById(id);
const csrf = '__CSRF__';
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function tenant(){ return $('tenant').value; }
function updateTenantNote(){
  $('tenantNote').textContent = tenant() === 'sfera'
    ? 'Демо-режим: тенант B использует общий тестовый магазин 1550204. В продакшене — отдельный MCP-токен на тенант.'
    : '';
}
function setStatus(t){ $('status').textContent = t; }
function show(obj){ $('out').textContent = JSON.stringify(obj, null, 2); }
async function api(path, opts){ const r = await fetch(path, opts); const t = await r.text(); try { return JSON.parse(t); } catch { return {ok:false, error:t}; } }
async function loadState(){
  updateTenantNote();
  const s = await api('/demo/state?tenant_id=' + encodeURIComponent(tenant()));
  renderOrders(s.orders || []); renderInvoices(s.invoices || []); renderIncoming(s.incoming || []); renderMatches(s.matches || []);
}
function renderOrders(rows){
  $('orders').innerHTML = '<tr><th>Заказ</th><th>Клиент</th><th>Сумма</th><th>Статус</th></tr>' +
    (rows.length ? rows.map(o => `<tr><td>${esc(o.order_id)}</td><td>${esc(o.client)}</td><td>${esc(o.amount)} ${esc(o.currency)}</td><td>${esc(o.status_label || o.status)}</td></tr>`).join('') : '<tr><td colspan="4" class="muted">пока пусто</td></tr>');
}
function renderInvoices(rows){
  $('invoices').innerHTML = '<tr><th>Счёт</th><th>Сумма</th><th>Статус</th><th>Ссылка</th></tr>' +
    (rows.length ? rows.map(i => `<tr><td>${esc(i.invoice_id)}</td><td>${esc(i.amount)} ${esc(i.currency)}</td><td>${esc(i.status_label || i.status)}</td><td>${i.url ? `<a href="${esc(i.url)}" target="_blank">открыть</a>` : '—'}</td></tr>`).join('') : '<tr><td colspan="4" class="muted">пока пусто</td></tr>');
}
function renderIncoming(rows){
  $('incoming').innerHTML = '<tr><th>От кого</th><th>Заказ</th><th>Клиент</th><th>Сумма</th><th>Статус</th><th>Ссылка</th></tr>' +
    (rows.length ? rows.map(i => `<tr><td>${esc(i.from_tenant_name)}</td><td>${esc(i.order_id)}</td><td>${esc(i.client)}</td><td>${esc(i.amount)} ${esc(i.currency)}</td><td>${esc(i.status_label || i.status)}</td><td>${i.url ? `<a href="${esc(i.url)}" target="_blank">открыть</a>` : '—'}</td></tr>`).join('') : '<tr><td colspan="6" class="muted">пока пусто</td></tr>');
}
function renderMatches(rows){
  $('matches').innerHTML = '<tr><th>Платёж</th><th>Счёт</th><th>Уверенность</th><th>Решение</th></tr>' +
    (rows.length ? rows.map(m => `<tr><td>${esc(m.payment_id)}</td><td>${esc(m.invoice_id)}</td><td>${Number(m.confidence).toFixed(2)}</td><td>${esc(m.decision_label || m.decision)}</td></tr>`).join('') : '<tr><td colspan="4" class="muted">пока пусто</td></tr>');
}
async function createInvoice(){
  $('create').disabled = true; setStatus('создаю счёт…');
  try {
    const res = await api('/demo/create', {method:'POST', headers:{'Content-Type':'application/json','X-CSRF-Token':csrf,'Idempotency-Key':crypto.randomUUID()}, body: JSON.stringify({text: $('text').value, tenant_id: tenant(), recipient_tenant_id: $('recipient').value || null})});
    show(res); setStatus(res.ok ? 'счёт создан' : (String(res.error || '').includes('токен') ? 'нет токена тенанта' : 'нужны данные')); await loadState();
  } catch(e){ show({ok:false, error:String(e)}); setStatus('ошибка'); }
  finally { $('create').disabled = false; }
}
async function syncPayments(){
  $('sync').disabled = true; setStatus('синхронизирую…');
  try {
    const res = await api('/demo/sync', {method:'POST', headers:{'Content-Type':'application/json','X-CSRF-Token':csrf}, body: JSON.stringify({tenant_id: tenant()})});
    show(res); setStatus(res.ok ? 'синхронизировано' : 'ошибка'); await loadState();
  } catch(e){ show({ok:false, error:String(e)}); setStatus('ошибка'); }
  finally { $('sync').disabled = false; }
}
async function showTools(){
  setStatus('запрашиваю tools/list…');
  try { const res = await api('/demo/tools'); show(res); setStatus(res.ok ? 'инструменты получены' : 'ошибка'); }
  catch(e){ show({ok:false, error:String(e)}); setStatus('ошибка'); }
}
$('create').onclick = createInvoice;
$('sync').onclick = syncPayments;
$('tools').onclick = showTools;
$('tenant').onchange = loadState;
loadState();
</script>
</body>
</html>"""


def _context(tenant_id: str | None):
    settings = get_settings()
    registry = TenantRegistry(settings.config_dir)
    tid = tenant_id or "romashka"
    return settings, tid, registry.get(tid)


def _mcp_for(settings, tenant: dict[str, Any]) -> MCPClient:
    ref = tenant.get("credentials", {}).get("mcp_token_ref", "env:MCP_TOKEN")
    token = getattr(settings, ref[4:].lower(), "") if ref.startswith("env:") else ""
    if not token:
        raise ConfigError(
            f"не задан токен для тенанта {tenant.get('tenant_id')}: "
            f"заполните {ref[4:]} в .env"
        )
    return MCPClient(settings.mcp_base_url, token)


@router.get("/demo", response_class=HTMLResponse, response_model=None)
async def demo_page(request: Request) -> HTMLResponse | RedirectResponse:
    settings = get_settings()
    if not settings.demo_enabled:
        raise HTTPException(status_code=404, detail="Demo disabled")
    session = getattr(request, "session", {})
    if not session.get("admin"):
        return RedirectResponse("/login", status_code=303)
    csrf = session.get("csrf") or new_csrf_token()
    session["csrf"] = csrf
    return HTMLResponse(DEMO_HTML.replace("__CSRF__", csrf))


@router.get("/demo/tools")
async def demo_tools(_: str = Depends(require_admin)) -> dict[str, Any]:
    settings = get_settings()
    client = MCPClient(settings.mcp_base_url, settings.mcp_token)
    try:
        tools = await client.list_tools()
        return {"ok": True, "tools": tools}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    finally:
        await client.aclose()


@router.post("/demo/create")
async def demo_create(
    request: Request, _: str = Depends(require_admin)
) -> dict[str, Any]:
    body = await request.json()
    text = (body.get("text") or "").strip()
    if not text:
        return {"ok": False, "error": "Пустой текст"}
    recipient_tenant_id = (body.get("recipient_tenant_id") or "").strip() or None
    idempotency_key = request.headers.get("Idempotency-Key") or body.get("idempotency_key")
    settings = get_settings()
    conn = get_connection(settings.db_path)
    mcp: MCPClient | None = None
    try:
        _, tenant_id, tenant = _context(body.get("tenant_id"))
        provider, model = provider_for_tenant(settings, conn, tenant_id)
        mcp = _mcp_for(settings, tenant)
        return await create_invoice_from_text(
            text,
            tenant_id,
            tenant,
            provider,
            model,
            mcp,
            conn,
            recipient_tenant_id=recipient_tenant_id,
            idempotency_key=idempotency_key,
        )
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    finally:
        conn.close()
        if mcp is not None:
            await mcp.aclose()


@router.get("/demo/state")
async def demo_state(
    tenant_id: str = "romashka", _: str = Depends(require_admin)
) -> dict[str, Any]:
    settings = get_settings()
    conn = get_connection(settings.db_path)
    try:
        registry = TenantRegistry(settings.config_dir)
        registry.get(tenant_id)
        orders = OrderRepository(conn).list_by_tenant(tenant_id)
        all_invoices = InvoiceRepository(conn).list_all()
        invoices = [i for i in all_invoices if i.tenant_id == tenant_id]
        incoming: list[dict[str, Any]] = []
        rows = conn.execute(
            """SELECT invoice_id FROM invoices
               WHERE recipient_tenant_id = ? AND tenant_id != ?""",
            (tenant_id, tenant_id),
        ).fetchall()
        for row in rows:
            inv = InvoiceRepository(conn).get(row["invoice_id"])
            if not inv.order_id:
                continue
            order = OrderRepository(conn).get(inv.order_id)
            item = invoice_dict(inv)
            item["client"] = order.client
            item["from_tenant_id"] = inv.tenant_id
            item["from_tenant_name"] = (
                registry.get(inv.tenant_id).get("display_name") or inv.tenant_id
            )
            incoming.append(item)
        payments = PaymentRepository(conn).list_all(tenant_id)
        matches = MatchRepository(conn).list_all(tenant_id)
        for match in matches:
            match["decision_label"] = match_decision_label(str(match.get("decision", "")))
        return {
            "ok": True,
            "orders": [order_dict(o) for o in orders],
            "invoices": [invoice_dict(i) for i in invoices],
            "incoming": incoming,
            "payments": [payment_dict(p) for p in payments],
            "matches": matches,
        }
    finally:
        conn.close()


@router.post("/demo/sync")
async def demo_sync(
    request: Request, _: str = Depends(require_admin)
) -> dict[str, Any]:
    body = await request.json()
    settings = get_settings()
    conn = get_connection(settings.db_path)
    mcp: MCPClient | None = None
    try:
        _, tenant_id, tenant = _context(body.get("tenant_id"))
        mcp = _mcp_for(settings, tenant)
        return await sync_payments(tenant_id, tenant, mcp, conn)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    finally:
        conn.close()
        if mcp is not None:
            await mcp.aclose()
