"""Testes da lógica de alertas (queda/volta)."""
from app.alerts import record_check
from app.database import connect, init_db


def novo_banco():
    conn = connect(":memory:")
    init_db(conn)
    conn.execute("INSERT INTO hosts (name, address) VALUES ('Servidor', '10.0.0.1')")
    conn.commit()
    return conn


def test_primeira_checagem_online_nao_alerta():
    conn = novo_banco()
    assert record_check(conn, 1, "Servidor", True, 5.0) is None


def test_primeira_checagem_offline_alerta_down():
    conn = novo_banco()
    alerta = record_check(conn, 1, "Servidor", False, None)
    assert alerta["kind"] == "down"


def test_queda_e_volta_geram_alertas_sem_repetir():
    conn = novo_banco()
    record_check(conn, 1, "Servidor", True, 5.0)
    assert record_check(conn, 1, "Servidor", False, None)["kind"] == "down"
    # Continua offline: não repete o alerta
    assert record_check(conn, 1, "Servidor", False, None) is None
    assert record_check(conn, 1, "Servidor", True, 7.0)["kind"] == "up"
    total = conn.execute("SELECT COUNT(*) AS n FROM alerts").fetchone()["n"]
    assert total == 2
