"""Testes das estatísticas: uptime, perda, latência média/mín/máx, jitter e resumo."""
import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture()
def client():
    return TestClient(create_app(db_path=":memory:", start_loop=False))


def _host_com_historico(client):
    """Cria um host e injeta checagens direto no banco (3 online, 1 offline)."""
    host_id = client.post(
        "/api/hosts", json={"name": "Roteador", "address": "192.168.0.1", "device_type": "roteador"}
    ).json()["id"]
    conn = client.app.state.db
    for online, latencia in [(1, 10.0), (1, 14.0), (0, None), (1, 12.0)]:
        conn.execute(
            "INSERT INTO checks (host_id, online, latency_ms, temperature_c) VALUES (?, ?, ?, ?)",
            (host_id, online, latencia, 45.0 if online else None),
        )
    conn.execute(
        "INSERT INTO alerts (host_id, kind, message) VALUES (?, 'down', 'Roteador ficou offline')",
        (host_id,),
    )
    conn.commit()
    return host_id


def test_estatisticas_no_card_do_host(client):
    _host_com_historico(client)
    host = client.get("/api/hosts").json()[0]
    assert host["uptime_pct"] == 75.0
    assert host["packet_loss_pct"] == 25.0
    assert host["latency_avg_ms"] == 12.0
    assert host["latency_min_ms"] == 10.0
    assert host["latency_max_ms"] == 14.0
    assert host["jitter_ms"] == 3.0  # (|14-10| + |12-14|) / 2
    assert host["checks_total"] == 4
    assert host["stats_window"] == "24h"
    assert host["last_down_at"] is not None


def test_detalhe_do_host_com_alertas(client):
    host_id = _host_com_historico(client)
    detalhe = client.get(f"/api/hosts/{host_id}").json()
    assert detalhe["name"] == "Roteador"
    assert detalhe["uptime_pct"] == 75.0
    assert len(detalhe["alerts"]) == 1
    assert client.get("/api/hosts/9999").status_code == 404
    # Filtro de alertas por host
    assert len(client.get(f"/api/alerts?host_id={host_id}").json()) == 1
    assert client.get("/api/alerts?host_id=9999").json() == []


def test_resumo_geral(client):
    _host_com_historico(client)
    client.post("/api/hosts", json={"name": "Novo", "address": "10.0.0.9"})  # sem checagem
    resumo = client.get("/api/summary").json()
    assert resumo["total_hosts"] == 2
    assert resumo["online"] == 1
    assert resumo["offline"] == 0
    assert resumo["aguardando"] == 1
    assert resumo["avg_latency_ms"] == 12.0  # última latência do host online
    assert resumo["alerts_24h"] == 1
    assert resumo["uptime_pct_24h"] == 75.0


def test_host_sem_historico_nao_quebra(client):
    client.post("/api/hosts", json={"name": "Novo", "address": "10.0.0.9"})
    host = client.get("/api/hosts").json()[0]
    assert host["uptime_pct"] is None
    assert host["jitter_ms"] is None
    assert host["last_down_at"] is None
