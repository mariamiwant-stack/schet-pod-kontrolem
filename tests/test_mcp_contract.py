from datetime import UTC, datetime

from app.mcp.client import MCP_TOOLS, TOOL_ALIASES, FakeMCPClient
from app.services.payments import _to_utc_iso


def test_mcp_actual_tool_names() -> None:
    assert "get_payments" in MCP_TOOLS
    assert "get_refunds" in MCP_TOOLS
    assert TOOL_ALIASES["get_payments_list"] == "get_payments"
    assert TOOL_ALIASES["get_refunds_list"] == "get_refunds"


def test_mcp_dates_have_no_microseconds() -> None:
    moment = datetime(2026, 12, 5, 10, 0, 0, 123456, tzinfo=UTC)
    assert _to_utc_iso(moment) == "2026-12-05T10:00:00Z"


async def test_fake_supports_docs_alias() -> None:
    fake = FakeMCPClient()
    assert await fake.call_tool("get_payments_list", {}) == {"items": []}
    assert await fake.call_tool("get_refunds_list", {}) == {"items": []}
