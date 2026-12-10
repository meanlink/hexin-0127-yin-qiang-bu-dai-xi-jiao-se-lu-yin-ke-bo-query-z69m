"""Install stable fixtures and replay the actual command handlers."""
import json
from pathlib import Path

from domain import characters, takes, licenses, captions
from domain import samples as voice_samples
from runtime.errors import BusinessError

DATA = Path(__file__).resolve().parents[1] / "fixtures" / "desk.json"
MODULES = {
    'characters': characters,
    'takes': takes,
    'licenses': licenses,
    'captions': captions,
    'samples': voice_samples,
}


def samples():
    return json.loads(DATA.read_text(encoding="utf-8"))


def seed(conn):
    source = samples()
    for key, module in MODULES.items():
        record = source[key]
        if module.current(conn, record["ref"]) is None:
            module.apply(conn, record, "operator")
    return {"examples": len(source), "desk": 'sample-lantern'}


def demo(conn):
    source = samples()
    target = source['samples']["ref"]
    clean = voice_samples.inspect(conn, {"ref": target}, "viewer")
    changed = {**source['samples'], **{'read_enabled': False}, "ref": "correction-example"}
    dirty = voice_samples.apply(conn, changed, "operator")
    reference = source['characters']["ref"]
    stop = characters.withdraw(conn, {"ref": reference, "expected_revision": 1, "reason": "source change"}, "admin")
    now = voice_samples.inspect(conn, {"ref": target}, "viewer")
    return {"result": clean, "dirty": dirty, "source_revision": stop, "current_view": now}
