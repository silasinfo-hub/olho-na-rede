"""Testes da API REST (banco em memória, sem loop de checagem)."""
import pytest
from fastapi.testclient import TestClient

from app import checker
from app.main import create_app


@pytest.fixture()
def client():
    return TestClient(create_app(db_path=":memory:", start_loop=False))


def test_crud_de_hosts(client):
    resp = client.post("/api/hosts", json={"name": "Roteador", "address": "192.168.0.1"})
    assert resp.status_code == 201
    host_id = resp.json()["id"]

    hosts = client.get("/api/hosts").json()
    assert len(hosts) == 1 and hosts[0]["name"] == "Roteador"
    assert hosts[0]["online"] is None  # ainda não foi checado

    assert client.delete(f"/api/hosts/{host_id}").status_code == 204
    assert client.get("/api/hosts").json() == []
    assert client.delete(f"/api/hosts/{host_id}").status_code == 404


def test_check_manual_gera_metrica_e_alerta(client, monkeypatch):
    host_id = client.post(
        "/api/hosts", json={"name": "Site", "address": "exemplo.com", "check_type": "http"}
    ).json()["id"]

    monkeypatch.setattr(checker, "check_host", lambda *a: (True, 12.5))
    resp = client.post(f"/api/hosts/{host_id}/check").json()
    assert resp["online"] is True and resp["latency_ms"] == 12.5

    monkeypatch.setattr(checker, "check_host", lambda *a: (False, None))
    resp = client.post(f"/api/hosts/{host_id}/check").json()
    assert resp["alert"]["kind"] == "down"

    metricas = client.get(f"/api/metrics?host_id={host_id}").json()
    assert len(metricas) == 2 and metricas[0]["latency_ms"] == 12.5

    alertas = client.get("/api/alerts").json()
    assert len(alertas) == 1 and alertas[0]["host_name"] == "Site"


def test_dashboard_responde(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Olho na Rede" in resp.text


def test_tipo_de_equipamento_e_temperatura(client, monkeypatch):
    host = client.post("/api/hosts", json={
        "name": "Switch core", "address": "10.0.0.2", "device_type": "switch",
    }).json()
    assert host["device_type"] == "switch"
    monkeypatch.setattr(checker, "check_host", lambda *a: (True, 3.0))
    monkeypatch.setattr(checker, "collect_temperature", lambda *a: 47.0)
    resp = client.post(f"/api/hosts/{host['id']}/check").json()
    assert resp["temperature_c"] == 47.0
    assert client.get("/api/hosts").json()[0]["temperature_c"] == 47.0
    assert client.get(f"/api/metrics?host_id={host['id']}").json()[0]["temperature_c"] == 47.0
