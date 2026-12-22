"""Camada de banco de dados do Olho na Rede (SQLite, biblioteca padrão).

Tabelas:
- hosts:   equipamentos/serviços monitorados
- checks:  histórico de checagens (status + latência) — alimenta os gráficos
- alerts:  eventos de queda/volta de cada host
"""
import os
import sqlite3
from pathlib import Path

# Caminho do banco: variável de ambiente ou data/olho.db na raiz do projeto
DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "olho.db"


def get_db_path() -> str:
    return os.getenv("OLHO_DB_PATH", str(DEFAULT_DB))


def connect(db_path: str | None = None) -> sqlite3.Connection:
    path = db_path or get_db_path()
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS hosts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            address TEXT NOT NULL,
            check_type TEXT NOT NULL DEFAULT 'ping',  -- 'ping' ou 'http'
            device_type TEXT NOT NULL DEFAULT 'outro', -- roteador/switch/computador/servidor/outro
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            host_id INTEGER NOT NULL REFERENCES hosts(id) ON DELETE CASCADE,
            online INTEGER NOT NULL,                  -- 1 = online, 0 = offline
            latency_ms REAL,                          -- NULL quando offline
            temperature_c REAL,                       -- temperatura em °C (SNMP), NULL se não coletada
            checked_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            host_id INTEGER NOT NULL REFERENCES hosts(id) ON DELETE CASCADE,
            kind TEXT NOT NULL,                       -- 'down' (caiu) ou 'up' (voltou)
            message TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        """
    )
    conn.commit()
