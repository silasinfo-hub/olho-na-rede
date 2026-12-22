"""Registro de checagens e geração de alertas de queda/volta."""
import sqlite3


def record_check(
    conn: sqlite3.Connection,
    host_id: int,
    host_name: str,
    online: bool,
    latency_ms: float | None,
    temperature_c: float | None = None,
) -> dict | None:
    """Salva a checagem no histórico e gera alerta se o status mudou.

    Retorna o alerta criado (dict) ou None se nada mudou.
    Regra: primeira checagem offline já alerta 'down'; primeira online, não.
    """
    previous = conn.execute(
        "SELECT online FROM checks WHERE host_id = ? ORDER BY id DESC LIMIT 1",
        (host_id,),
    ).fetchone()

    conn.execute(
        "INSERT INTO checks (host_id, online, latency_ms, temperature_c) VALUES (?, ?, ?, ?)",
        (host_id, int(online), latency_ms, temperature_c),
    )

    alert = None
    was_online = bool(previous["online"]) if previous else None
    if not online and was_online is not False:
        alert = ("down", f"{host_name} ficou offline")
    elif online and was_online is False:
        alert = ("up", f"{host_name} voltou a ficar online")

    if alert:
        kind, message = alert
        conn.execute(
            "INSERT INTO alerts (host_id, kind, message) VALUES (?, ?, ?)",
            (host_id, kind, message),
        )
    conn.commit()
    return {"host_id": host_id, "kind": alert[0], "message": alert[1]} if alert else None
