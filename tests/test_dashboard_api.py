"""Owner dashboard auth and analytics endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from src.api.main import create_app
from src.config import Settings


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        sqlite_db_path=str(tmp_path / "dash.db"),
        invoice_output_dir=str(tmp_path / "invoices"),
        llm_api_key="k",
        llm_base_url="https://llm.example/v1",
        llm_model="m",
        telegram_bot_token="",
    )


SIGNUP = {
    "bakery_name": "مخبز الجادور",
    "owner_name": "أم محمد",
    "email": "Owner@Example.com",
    "password": "correct-horse-1",
}


def test_signup_login_me_and_duplicate_email(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path), enable_telegram_poller=False)
    with TestClient(app) as client:
        r = client.post("/api/auth/signup", json=SIGNUP)
        assert r.status_code == 201
        token = r.json()["token"]
        assert r.json()["user"]["email"] == "owner@example.com"
        assert "password" not in str(r.json())

        me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["bakery_name"] == "مخبز الجادور"

        dup = client.post("/api/auth/signup", json=SIGNUP)
        assert dup.status_code == 409

        ok = client.post(
            "/api/auth/login", json={"email": "OWNER@example.com", "password": SIGNUP["password"]}
        )
        assert ok.status_code == 200
        bad = client.post("/api/auth/login", json={"email": SIGNUP["email"], "password": "nope"})
        assert bad.status_code == 401


def test_dashboard_requires_token_and_returns_data(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path), enable_telegram_poller=False)
    with TestClient(app) as client:
        assert client.get("/api/dashboard/summary").status_code == 401
        assert client.get("/api/dashboard/inventory").status_code == 401
        forged = {"Authorization": "Bearer abc.def.ghi"}
        assert client.get("/api/dashboard/summary", headers=forged).status_code == 401

        token = client.post("/api/auth/signup", json=SIGNUP).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        summary = client.get("/api/dashboard/summary", headers=headers).json()
        assert summary["pending_approvals"] == 0
        assert len(summary["series_7d"]) == 7
        assert summary["orders_today"] == 0

        inventory = client.get("/api/dashboard/inventory", headers=headers).json()
        assert len(inventory) > 10
        assert {r["status"] for r in inventory} <= {"ok", "low", "out"}

        menu = client.get("/api/menu").json()
        assert menu and {"item_id", "name_ar", "price_jod"} <= set(menu[0])


def test_short_password_rejected(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path), enable_telegram_poller=False)
    with TestClient(app) as client:
        r = client.post("/api/auth/signup", json={**SIGNUP, "password": "short"})
        assert r.status_code == 422
