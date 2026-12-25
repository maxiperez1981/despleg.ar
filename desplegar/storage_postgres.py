import hashlib
import re

from werkzeug.exceptions import NotFound
from werkzeug.security import check_password_hash, generate_password_hash

from .config import ADMIN_PASSWORD, ADMIN_USERNAME, DATABASE_URL
from .postgres_schema import PG_SCHEMA
from .utils import repair_encoding

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
except Exception:
    psycopg2 = None
    RealDictCursor = None


_SCHEMA_READY = False


class ConcurrentUpdateError(RuntimeError):
    """The case changed after it was loaded."""


def is_available(database_url=DATABASE_URL):
    return bool(database_url and psycopg2)


def connect(database_url=DATABASE_URL, enabled=True):
    if not enabled or not is_available(database_url):
        return None
    return psycopg2.connect(database_url)


def _same_password(stored, password):
    if re.fullmatch(r"[0-9a-f]{64}", stored or ""):  # formato anterior (SHA-256 sin sal)
        return stored == hashlib.sha256(password.encode("utf-8")).hexdigest()
    return check_password_hash(stored or "", password)


def init_schema(enabled=True, database_url=DATABASE_URL, admin_username=ADMIN_USERNAME, admin_password=ADMIN_PASSWORD):
    global _SCHEMA_READY
    if _SCHEMA_READY or not enabled or not is_available(database_url):
        return False
    with connect(database_url=database_url, enabled=enabled) as conn:
        with conn.cursor() as cur:
            cur.execute("select pg_advisory_xact_lock(hashtext('despleg.ar:esquema'))")
            cur.execute(PG_SCHEMA)
            cur.execute("select password_hash from usuarios where id='admin'")
            stored = cur.fetchone()
            if stored and not _same_password(stored[0], admin_password or ""):
                cur.execute("update usuarios set session_version=session_version+1 where id='admin'")
            password_hash = generate_password_hash(admin_password or "", method="pbkdf2:sha256")
            cur.execute(
                """
                insert into usuarios(id, username, password_hash, role)
                values (%s, %s, %s, 'admin')
                on conflict (id) do update set username=excluded.username, password_hash=excluded.password_hash, is_active=true
                """,
                ("admin", admin_username, password_hash),
            )
    _SCHEMA_READY = True
    return True


def parse_pg_time(value):
    if not value:
        return None
    return str(value).replace("Z", "+00:00")


def list_situations(enabled=True):
    init_schema(enabled=enabled)
    with connect(enabled=enabled) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("select raw_json, revision from casos order by updated_at desc")
        items = []
        for row in cur.fetchall():
            item = repair_encoding(dict(row["raw_json"]))
            item["_revision"] = row["revision"]
            items.append(item)
        return items


def load_situation(sid, enabled=True):
    init_schema(enabled=enabled)
    with connect(enabled=enabled) as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("select raw_json, revision from casos where id=%s", (sid,))
        row = cur.fetchone()
    if not row:
        raise NotFound()
    situation = repair_encoding(dict(row["raw_json"]))
    situation["_revision"] = row["revision"]
    return situation
