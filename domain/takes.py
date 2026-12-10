"""口白录音实测 · 印腔 · 布袋戏角色录音可播查询。"""
from math import exp, isfinite, log1p
from hashlib import blake2b
import re
import unicodedata

from domain.contract import require_bool, require_text, require_int
from domain import characters as characters_module
from runtime.errors import BusinessError


def derive(conn, duration_ms, pitch_hz, rasp, cadence, characters):
    if duration_ms < 450 or (pitch_hz > 300 and rasp > 70):
        raise BusinessError('Recording profile has insufficient or clipped speech', code='domain_rejection')
    return {'timbre': 'husky' if rasp >= 50 else 'clear', 'key_space': 'short' if duration_ms <= 12000 else 'extended'}


def current(conn, reference):
    return conn.execute(
        "SELECT * FROM takes_current WHERE ref=?",
        (reference,),
    ).fetchone()


def read_live(conn, reference):
    row = current(conn, reference)
    if row is None or row["withdrawn"]:
        return None
    characters = characters_module.read_live(conn, row["characters_ref"])
    if characters is None or characters["revision"] != row["characters_revision"]:
        return None
    return dict(row)


def apply(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    expect = require_int(body, "expected_revision", 0, 1000000000, default=0)
    source = require_text(body, "source", limit=80, default=role)
    old = current(conn, reference)
    observed = old["revision"] if old else 0
    if expect != observed:
        raise BusinessError("Revision changed since last inspection", code="stale_revision")
    if old and old["withdrawn"]:
        raise BusinessError("Withdrawn references are closed", code="withdrawn")
    duration_ms = require_int(body, 'duration_ms', 100, 120000)
    pitch_hz = require_int(body, 'pitch_hz', 50, 500)
    rasp = require_int(body, 'rasp', 0, 100)
    cadence = require_int(body, 'cadence', 10, 600)
    characters = characters_module.read_live(conn, require_text(body, 'characters', limit=80))
    if characters is None:
        raise BusinessError("Unavailable characters reference", code="stale_reference")
    outcome = derive(conn, duration_ms, pitch_hz, rasp, cadence, characters)
    record = {
        'duration_ms': duration_ms,
        'pitch_hz': pitch_hz,
        'rasp': rasp,
        'cadence': cadence,
        'characters_ref': characters["ref"],
        'characters_revision': characters["revision"],
        **outcome,
    }
    save(conn, reference, observed + 1, 0, source, observed or None, record)
    return dict(current(conn, reference))


def save(conn, reference, revision, withdrawn, source, prior, record):
    conn.execute(
        "INSERT INTO takes_revisions (ref, revision, withdrawn, source, prior, duration_ms, pitch_hz, rasp, cadence, timbre, key_space, characters_ref, characters_revision) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (reference, revision, withdrawn, source, prior, *(record[k] for k in (
            'duration_ms',
            'pitch_hz',
            'rasp',
            'cadence',
            'timbre',
            'key_space',
            'characters_ref',
            'characters_revision',
        ))),
    )


def inspect(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    row = current(conn, reference)
    if row is None:
        raise BusinessError("Reference does not exist", 404, code="not_found")
    active = read_live(conn, reference)
    if active is None and role == "viewer":
        return {"ref": reference, "revision": row["revision"], "status": "unavailable"}
    return {**dict(row), "status": "current" if active is not None else "unavailable"}


def history(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    prior_to = require_int(body, "before_revision", 1, 1000000001, default=1000000001)
    maximum = require_int(body, "limit", 1, 100, default=25)
    rows = conn.execute(
        "SELECT * FROM takes_revisions WHERE ref=? AND revision<? ORDER BY revision DESC LIMIT ?",
        (reference, prior_to, maximum),
    ).fetchall()
    if not rows and current(conn, reference) is None:
        raise BusinessError("Reference does not exist", 404, code="not_found")
    return {"ref": reference, "revisions": [dict(row) for row in rows]}


def withdraw(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    expect = require_int(body, "expected_revision", 1, 1000000000)
    reason = require_text(body, "reason", limit=80)
    old = current(conn, reference)
    if old is None:
        raise BusinessError("Reference does not exist", 404, code="not_found")
    if old["revision"] != expect:
        raise BusinessError("Revision changed since last inspection", code="stale_revision")
    if old["withdrawn"]:
        return {"ref": reference, "revision": expect, "status": "withdrawn"}
    save(conn, reference, expect + 1, 1, reason, expect, old)
    return {"ref": reference, "revision": expect + 1, "status": "withdrawn"}


def available(conn, body, role):
    cursor = require_text(body, "after", limit=80, default="", allow_empty=True)
    maximum = require_int(body, "limit", 1, 100, default=25)
    candidates = conn.execute(
        "SELECT ref FROM takes_current WHERE ref>? AND withdrawn=0 ORDER BY ref",
        (cursor,),
    )
    entries = []
    for candidate in candidates:
        row = read_live(conn, candidate["ref"])
        if row is not None:
            entries.append(row)
            if len(entries) >= maximum:
                break
    return {"entries": entries, "after": entries[-1]["ref"] if len(entries) == maximum else None}
