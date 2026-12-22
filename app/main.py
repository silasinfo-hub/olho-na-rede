"""Olho na Rede — painel de monitoramento estilo Zabbix + Grafana.

Como rodar:  uvicorn app.main:app --reload   (depois abra http://localhost:8000)

A cada CHECK_INTERVAL_SECONDS (padrão 30s) o sistema checa todos os hosts
cadastrados, salva o resultado no SQLite e gera alertas de queda/volta.
"""
import asyncio
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import checker, stats
from .alerts import record_check
from .database import connect, init_db
from .models import HostCreate

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL_SECONDS", "30"))


def run_all_checks(conn: sqlite3.Connection) -> None:
    """Checa todos os hosts uma vez (usado pelo loop e pelos testes)."""
    for host in conn.execute("SELECT * FROM hosts").fetchall():
        online, latency = checker.check_host(host["address"], host["check_type"])
        temp = checker.collect_temperature(host["address"], host["device_type"])
        record_check(conn, host["id"], host["name"], online, latency, temp)


def create_app(db_path: str | None = None, start_loop: bool = True) -> FastAPI:
    conn = connect(db_path)
    init_db(conn)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        task = None
        if start_loop:
            async def loop():
                while True:
                    await asyncio.to_thread(run_all_checks, conn)
                    await asyncio.sleep(CHECK_INTERVAL)

            task = asyncio.create_task(loop())
        yield
        if task:
            task.cancel()

    app = FastAPI(title="Olho na Rede", lifespan=lifespan)
    app.state.db = conn

    # ---------- API ----------
    @app.get("/api/hosts")
    def list_hosts():
        """Hosts com status atual + estatísticas (uptime, perda, jitter etc.)."""
        rows = conn.execute(
            """
            SELECT h.*, c.online, c.latency_ms, c.temperature_c, c.checked_at
            FROM hosts h
            LEFT JOIN checks c ON c.id = (
                SELECT id FROM checks WHERE host_id = h.id ORDER BY id DESC LIMIT 1
            )
            ORDER BY h.id
            """
        ).fetchall()
        return [{**dict(r), **stats.host_stats(conn, r["id"])} for r in rows]

    @app.get("/api/hosts/{host_id}")
    def host_detail(host_id: int):
        """Detalhe de um host: dados, estatísticas e alertas recentes dele."""
        row = conn.execute(
            """
            SELECT h.*, c.online, c.latency_ms, c.temperature_c, c.checked_at
            FROM hosts h
            LEFT JOIN checks c ON c.id = (
                SELECT id FROM checks WHERE host_id = h.id ORDER BY id DESC LIMIT 1
            )
            WHERE h.id = ?
            """,
            (host_id,),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Host não encontrado")
        alertas = conn.execute(
            "SELECT * FROM alerts WHERE host_id = ? ORDER BY id DESC LIMIT 20",
            (host_id,),
        ).fetchall()
        return {
            **dict(row),
            **stats.host_stats(conn, host_id),
            "alerts": [dict(a) for a in alertas],
        }

    @app.get("/api/summary")
    def get_summary():
        """Resumo geral: total/online/offline, latência média, alertas em 24h."""
        return stats.summary(conn)

    @app.post("/api/hosts", status_code=201)
    def create_host(host: HostCreate):
        cur = conn.execute(
            "INSERT INTO hosts (name, address, check_type, device_type) VALUES (?, ?, ?, ?)",
            (host.name, host.address, host.check_type, host.device_type),
        )
        conn.commit()
        return {"id": cur.lastrowid, **host.model_dump()}

    @app.delete("/api/hosts/{host_id}", status_code=204)
    def delete_host(host_id: int):
        cur = conn.execute("DELETE FROM hosts WHERE id = ?", (host_id,))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(404, "Host não encontrado")

    @app.post("/api/hosts/{host_id}/check")
    def check_now(host_id: int):
        """Força uma checagem imediata de um host."""
        host = conn.execute("SELECT * FROM hosts WHERE id = ?", (host_id,)).fetchone()
        if not host:
            raise HTTPException(404, "Host não encontrado")
        online, latency = checker.check_host(host["address"], host["check_type"])
        temp = checker.collect_temperature(host["address"], host["device_type"])
        alert = record_check(conn, host_id, host["name"], online, latency, temp)
        return {"host_id": host_id, "online": online, "latency_ms": latency,
                "temperature_c": temp, "alert": alert}

    @app.get("/api/metrics")
    def metrics(host_id: int, limit: int = 60):
        """Histórico de latência de um host (para o gráfico), do mais antigo ao mais novo."""
        rows = conn.execute(
            "SELECT online, latency_ms, temperature_c, checked_at FROM checks "
            "WHERE host_id = ? ORDER BY id DESC LIMIT ?",
            (host_id, limit),
        ).fetchall()
        return [dict(r) for r in reversed(rows)]

    @app.get("/api/alerts")
    def list_alerts(limit: int = 50, host_id: int | None = None):
        """Alertas recentes; com ``host_id``, só os daquele equipamento."""
        sql = (
            "SELECT a.*, h.name AS host_name FROM alerts a "
            "JOIN hosts h ON h.id = a.host_id "
        )
        params: list = []
        if host_id is not None:
            sql += "WHERE a.host_id = ? "
            params.append(host_id)
        sql += "ORDER BY a.id DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    # ---------- Dashboard ----------
    @app.get("/")
    def dashboard():
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()
