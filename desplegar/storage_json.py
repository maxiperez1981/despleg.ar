import json
import os
import re
from pathlib import Path

from werkzeug.exceptions import NotFound

from .utils import now, repair_encoding


SID_RE = re.compile(r"^[a-f0-9]{12}$")


def path_for(data_dir, sid):
    if not SID_RE.match(sid or ""):
        raise NotFound()
    return Path(data_dir) / f"{sid}.json"


def list_situations(data_dir):
    out = []
    for path in Path(data_dir).glob("*.json"):
        try:
            obj = repair_encoding(json.loads(path.read_text(encoding="utf-8")))
            if obj.get("entity") == "situation":
                out.append(obj)
        except Exception:
            pass
    return sorted(out, key=lambda item: item.get("updated_at", ""), reverse=True)


def load_situation(data_dir, sid):
    path = path_for(data_dir, sid)
    if not path.exists():
        raise NotFound()
    return repair_encoding(json.loads(path.read_text(encoding="utf-8")))


def prepare_situation_for_save(situation):
    situation = repair_encoding(situation)
    situation["updated_at"] = now()
    return situation


def write_situation(data_dir, situation, temp_suffix=".tmp"):
    path = path_for(data_dir, situation["id"])
    tmp = path.with_suffix(temp_suffix)
    tmp.write_text(json.dumps(situation, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return situation


def save_situation(data_dir, situation, temp_suffix=".tmp"):
    situation = prepare_situation_for_save(situation)
    return write_situation(data_dir, situation, temp_suffix=temp_suffix)