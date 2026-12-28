"""Cuentas individuales, propiedad de las situaciones y límite de intentos de ingreso."""
import hashlib
import re
import secrets
from contextlib import contextmanager

from werkzeug.security import check_password_hash, generate_password_hash

from . import storage_postgres as pg
from .utils import repair_encoding

ADMIN_ID = "admin"
MIN_PASSWORD = 10
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")
WINDOW_MINUTES = 15
MAX_FAILS_ACCOUNT = 8
MAX_FAILS_IP = 40


@contextmanager
def cursor():
    from psycopg2.extras import RealDictCursor
    pg.init_schema()
    conn = pg.connect()
    try:
        with conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur
    finally:
        conn.close()


def hash_password(password):
    return generate_password_hash(password or "", method="pbkdf2:sha256")


def verify_password(stored, password):
    password = password or ""
    if re.fullmatch(r"[0-9a-f]{64}", stored or ""):  # formato anterior (SHA-256 sin sal)
        return secrets.compare_digest(stored, hashlib.sha256(password.encode("utf-8")).hexdigest())
    return check_password_hash(stored or "", password)


def authenticate(username, password):
    with cursor() as cur:
        cur.execute("select id, username, role, password_hash, is_active, session_version from usuarios where username=%s", (username or "",))
        row = cur.fetchone()
        if not row or not row["is_active"] or not verify_password(row["password_hash"], password):
            return None
        cur.execute("update usuarios set last_login_at=now() where id=%s", (row["id"],))
        return {k: row[k] for k in ("id", "username", "role", "is_active", "session_version")}


def get_user(user_id):
    with cursor() as cur:
        cur.execute("select id, username, role, is_active, session_version from usuarios where id=%s", (user_id,))
        row = cur.fetchone()
        return dict(row) if row else None


def list_users():
    with cursor() as cur:
        cur.execute("select id, username, role, is_active, last_login_at from usuarios where username not like '(%' order by created_at")
        return [dict(r) for r in cur.fetchall()]


def _check_password_rules(password):
    if len(password or "") < MIN_PASSWORD:
        raise ValueError(f"La contraseña necesita al menos {MIN_PASSWORD} caracteres.")


def create_user(username, password):
    username = (username or "").strip().lower()
    if not USERNAME_RE.match(username):
        raise ValueError("El usuario admite de 3 a 32 caracteres: minúsculas, números, punto, guion y guion bajo.")
    _check_password_rules(password)
    with cursor() as cur:
        cur.execute("select 1 from usuarios where lower(username)=%s", (username,))
        if cur.fetchone():
            raise ValueError("Ese usuario ya existe.")
        user_id = "u" + secrets.token_hex(8)
        cur.execute("insert into usuarios(id, username, password_hash, role) values (%s,%s,%s,'user')",
                    (user_id, username, hash_password(password)))
    return user_id


def set_password(user_id, password):
    if user_id == ADMIN_ID:
        raise ValueError("La contraseña de administración se define en la configuración del servidor.")
    _check_password_rules(password)
    with cursor() as cur:
        cur.execute("update usuarios set password_hash=%s, session_version=session_version+1 where id=%s",
                    (hash_password(password), user_id))
        return None


def record_password_reset(user_id, actor_id):
    """Quien restablece una contraseña puede entrar como esa persona: sus equipos tienen que saberlo."""
    with cursor() as cur:
        cur.execute("insert into equipo_registro(equipo_id, actor_id, detalle) "
                    "select m.equipo_id, %s, 'restableció la contraseña de ' || u.username "
                    "from equipo_miembros m join usuarios u on u.id=m.user_id where m.user_id=%s", (actor_id, user_id))


def set_active(user_id, active):
    if user_id == ADMIN_ID:
        raise ValueError("La cuenta de administración no se puede desactivar.")
    with cursor() as cur:
        cur.execute("update usuarios set is_active=%s where id=%s", (bool(active), user_id))


def _keys(ip, username):
    digest = lambda value: hashlib.sha256(value.encode("utf-8")).hexdigest()
    ip = ip or "?"
    return digest(f"cuenta:{ip}|{(username or '').lower()}"), digest(f"ip:{ip}")


def login_blocked(ip, username):
    with cursor() as cur:
        for key, limit in zip(_keys(ip, username), (MAX_FAILS_ACCOUNT, MAX_FAILS_IP)):
            cur.execute("select count(*) as n from rate_limit where ip_hash=%s and route='login' "
                        "and window_start > now() - (%s * interval '1 minute')", (key, WINDOW_MINUTES))
            if cur.fetchone()["n"] >= limit:
                return True
    return False


def login_failed(ip, username):
    with cursor() as cur:
        cur.execute("delete from rate_limit where route='login' and window_start < now() - interval '1 day'")
        for key in _keys(ip, username):
            cur.execute("insert into rate_limit(id, ip_hash, route) values (%s,%s,'login')", (secrets.token_hex(12), key))


def login_succeeded(ip, username):
    with cursor() as cur:
        cur.execute("delete from rate_limit where ip_hash=%s and route='login'", (_keys(ip, username)[0],))


def case_owner(sid):
    """Dueño de la situación, o None si no existe. Las anteriores a las cuentas son de administración."""
    with cursor() as cur:
        cur.execute("select coalesce(user_id, %s) as owner from casos where id=%s", (ADMIN_ID, sid))
        row = cur.fetchone()
        return row["owner"] if row else None


def list_owned_situations(user_id):
    with cursor() as cur:
        cur.execute("select raw_json, revision from casos where coalesce(user_id, %s)=%s order by updated_at desc",
                    (ADMIN_ID, user_id))
        items = []
        for row in cur.fetchall():
            item = repair_encoding(dict(row["raw_json"]))
            item["_revision"] = row["revision"]
            items.append(item)
        return items


def delete_situation(sid, user_id):
    with cursor() as cur:
        cur.execute("delete from casos where id=%s and coalesce(user_id, %s)=%s", (sid, ADMIN_ID, user_id))
        return cur.rowcount == 1
