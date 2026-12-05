from datetime import UTC, datetime

from cryptography.fernet import Fernet

from app.domain.enums import PaymentStatus
from app.domain.models import Payment
from app.security.auth import compare, hash_key
from app.security.crypto import decrypt_secret, encrypt_secret, mask_secret
from app.storage.repositories import (
    MatchRepository,
    PaymentRepository,
    TenantKeyRepository,
)


def test_hash_and_compare() -> None:
    digest = hash_key("secret")
    assert digest == hash_key("secret")
    assert digest != hash_key("other")
    assert compare("secret", "secret")
    assert not compare("secret", "other")


def test_secret_encryption_roundtrip() -> None:
    key = Fernet.generate_key().decode()
    token = encrypt_secret("sk-test-value", key)
    assert token != "sk-test-value"
    assert decrypt_secret(token, key) == "sk-test-value"
    assert mask_secret("sk-test-value") == "…alue"


def test_tenant_key_lifecycle(db_conn) -> None:
    repo = TenantKeyRepository(db_conn)
    key_id = repo.create("tenant-a", hash_key("key-a"), "sk_tenant_aa")
    row = repo.find_active_by_hash(hash_key("key-a"))
    assert row is not None and row["tenant_id"] == "tenant-a"
    assert repo.revoke("tenant-a", key_id)
    assert repo.find_active_by_hash(hash_key("key-a")) is None


def test_payments_are_tenant_scoped(db_conn) -> None:
    repo = PaymentRepository(db_conn)
    for pid, tenant_id in (("p-a", "a"), ("p-b", "b")):
        repo.upsert(Payment(
            payment_id=pid, amount="100.00", currency="RUB",
            status=PaymentStatus.SUCCEEDED, description="",
            created_at=datetime.now(UTC), tenant_id=tenant_id,
        ))
    assert [p.payment_id for p in repo.list_all("a")] == ["p-a"]
    assert [p.payment_id for p in repo.list_all("b")] == ["p-b"]


def test_matches_are_tenant_scoped(db_conn) -> None:
    repo = MatchRepository(db_conn)
    repo.create("p-a", "inv-a", 0.9, "auto", tenant_id="a")
    repo.create("p-b", "inv-b", 0.9, "auto", tenant_id="b")
    assert [m["payment_id"] for m in repo.list_all("a")] == ["p-a"]
    assert [m["payment_id"] for m in repo.list_all("b")] == ["p-b"]
