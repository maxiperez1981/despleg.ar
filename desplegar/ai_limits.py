"""Límite diario de uso de IA por cuenta. La cuenta de administración no tiene límite."""
import os
import secrets

from .accounts import cursor

# Rutas que terminan llamando a un modelo.
AI_ENDPOINTS = {
    "process_pending_entries_route", "retry_failed_entries_route", "start_reading_route",
    "generate_layers_route", "update_planes_route", "criteria_reading_route",
    "process_reviews_route", "resource", "moment", "advance_disposition", "advance_potential",
    "advance_research", "advance_leverage", "advance_interests", "advance_analysis",
    "advance_development", "conexiones_proponer", "conexiones_equipo_proponer", "vinculos_proponer", "marco_caso_proponer",
    "marco_equipo_proponer",
}


def _limit(name, default):
    try:
        return max(0, int(os.getenv(name, default)))
    except ValueError:
        return int(default)


def calls_exhausted(user_id):
    with cursor() as cur:
        cur.execute("select (select count(*) from ai_runs r join casos c on c.id=r.caso_id "
                    "where c.user_id=%s and r.created_at > now() - interval '24 hours') + "
                    "(select count(*) from conexion_pedidos where user_id=%s "
                    "and created_at > now() - interval '24 hours') as n", (user_id, user_id))
        return cur.fetchone()["n"] >= _limit("AI_DAILY_CALL_LIMIT", "150")


def take_transcription(user_id):
    """Anota una transcripción y dice si todavía entra en el cupo del día."""
    with cursor() as cur:
        cur.execute("delete from rate_limit where route='transcribe' and window_start < now() - interval '1 day'")
        cur.execute("select count(*) as n from rate_limit where route='transcribe' and user_id=%s", (user_id,))
        if cur.fetchone()["n"] >= _limit("AI_DAILY_TRANSCRIPTION_LIMIT", "40"):
            return False
        cur.execute("insert into rate_limit(id, user_id, route) values (%s,%s,'transcribe')",
                    (secrets.token_hex(12), user_id))
    return True
