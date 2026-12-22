"""Estatísticas de monitoramento calculadas a partir do histórico de checagens.

Janela padrão: últimas 24 horas. Se um host não tiver checagens nesse
período (ex.: acabou de ser cadastrado ou ficou parado), usa todo o
histórico disponível — o campo ``stats_window`` indica qual janela foi usada
(``"24h"`` ou ``"historico"``).

Métricas por host:
- uptime_pct:        % de checagens online (disponibilidade)
- packet_loss_pct:   % de checagens que falharam (perda estimada)
- latency_avg/min/max_ms: latência média, mínima e máxima das checagens online
- jitter_ms:         variação média da latência entre checagens consecutivas
- last_down_at:      quando foi a última checagem offline (histórico todo)
"""
import sqlite3


def _resumo_das_checagens(rows: list[sqlite3.Row]) -> dict:
    """Calcula as métricas a partir de uma lista de checagens (ordem cronológica)."""
    total = len(rows)
    if total == 0:
        return {
            "checks_total": 0,
            "uptime_pct": None,
            "packet_loss_pct": None,
            "latency_avg_ms": None,
            "latency_min_ms": None,
            "latency_max_ms": None,
            "jitter_ms": None,
        }
    online = sum(1 for r in rows if r["online"])
    latencias = [r["latency_ms"] for r in rows if r["online"] and r["latency_ms"] is not None]
    # Jitter: média das diferenças absolutas entre latências consecutivas
    jitter = None
    if len(latencias) >= 2:
        jitter = round(
            sum(abs(b - a) for a, b in zip(latencias, latencias[1:])) / (len(latencias) - 1), 2
        )
    return {
        "checks_total": total,
        "uptime_pct": round(online / total * 100, 1),
        "packet_loss_pct": round((total - online) / total * 100, 1),
        "latency_avg_ms": round(sum(latencias) / len(latencias), 2) if latencias else None,
        "latency_min_ms": round(min(latencias), 2) if latencias else None,
        "latency_max_ms": round(max(latencias), 2) if latencias else None,
        "jitter_ms": jitter,
    }


def host_stats(conn: sqlite3.Connection, host_id: int) -> dict:
    """Estatísticas de um host (últimas 24h; sem dados, usa o histórico todo)."""
    rows = conn.execute(
        "SELECT online, latency_ms, checked_at FROM checks "
        "WHERE host_id = ? AND checked_at >= datetime('now', '-24 hours') ORDER BY id",
        (host_id,),
    ).fetchall()
    janela = "24h"
    if not rows:
        rows = conn.execute(
            "SELECT online, latency_ms, checked_at FROM checks WHERE host_id = ? ORDER BY id",
            (host_id,),
        ).fetchall()
        janela = "historico"
    stats = _resumo_das_checagens(rows)
    stats["stats_window"] = janela
    # Última queda = início da sequência offline mais recente (quando caiu),
    # considerando o histórico inteiro, não só a janela de 24h
    ultima_offline = conn.execute(
        "SELECT id FROM checks WHERE host_id = ? AND online = 0 ORDER BY id DESC LIMIT 1",
        (host_id,),
    ).fetchone()
    if ultima_offline:
        online_anterior = conn.execute(
            "SELECT COALESCE(MAX(id), 0) AS id FROM checks "
            "WHERE host_id = ? AND online = 1 AND id < ?",
            (host_id, ultima_offline["id"]),
        ).fetchone()["id"]
        inicio = conn.execute(
            "SELECT MIN(checked_at) AS t FROM checks "
            "WHERE host_id = ? AND online = 0 AND id > ? AND id <= ?",
            (host_id, online_anterior, ultima_offline["id"]),
        ).fetchone()
        stats["last_down_at"] = inicio["t"]
    else:
        stats["last_down_at"] = None
    return stats


def summary(conn: sqlite3.Connection) -> dict:
    """Resumo geral para o topo do painel: totais, latência média e alertas/24h."""
    hosts = conn.execute(
        """
        SELECT c.online, c.latency_ms
        FROM hosts h
        LEFT JOIN checks c ON c.id = (
            SELECT id FROM checks WHERE host_id = h.id ORDER BY id DESC LIMIT 1
        )
        """
    ).fetchall()
    online = sum(1 for h in hosts if h["online"] == 1)
    offline = sum(1 for h in hosts if h["online"] == 0)
    latencias = [h["latency_ms"] for h in hosts if h["online"] == 1 and h["latency_ms"] is not None]
    alertas_24h = conn.execute(
        "SELECT COUNT(*) AS n FROM alerts WHERE created_at >= datetime('now', '-24 hours')"
    ).fetchone()["n"]
    # Disponibilidade geral: % de checagens online de todos os hosts nas últimas 24h
    janela = conn.execute(
        "SELECT COUNT(*) AS total, COALESCE(SUM(online), 0) AS online FROM checks "
        "WHERE checked_at >= datetime('now', '-24 hours')"
    ).fetchone()
    uptime_geral = (
        round(janela["online"] / janela["total"] * 100, 1) if janela["total"] else None
    )
    return {
        "total_hosts": len(hosts),
        "online": online,
        "offline": offline,
        "aguardando": len(hosts) - online - offline,
        "avg_latency_ms": round(sum(latencias) / len(latencias), 2) if latencias else None,
        "alerts_24h": alertas_24h,
        "uptime_pct_24h": uptime_geral,
    }
