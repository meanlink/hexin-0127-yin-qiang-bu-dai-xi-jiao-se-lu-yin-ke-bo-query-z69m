"""口白可播授权 · 印腔 · 布袋戏角色录音可播查询。"""
from math import exp, isfinite, log1p
from hashlib import blake2b
import re
import unicodedata

from domain.contract import require_bool, require_text, require_int
from domain import takes as takes_module
from runtime.errors import BusinessError


def derive(conn, territory, end_ms, enabled, owner, takes):
    if territory not in {'馆内','巡演','线上'} or end_ms > takes['duration_ms']:
        raise BusinessError('License cannot go past the registered take', code='domain_rejection')
    return {'valid_mode': 'licensed' if enabled else 'closed', 'licensed_end': end_ms if enabled else 0}


def current(conn, reference):
    return conn.execute(
        "SELECT * FROM licenses_current WHERE ref=?",
        (reference,),
    ).fetchone()


def read_live(conn, reference):
    row = current(conn, reference)
    if row is None or row["withdrawn"]:
        return None
    takes = takes_module.read_live(conn, row["takes_ref"])
    if takes is None or takes["revision"] != row["takes_revision"]:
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
    territory = require_text(body, 'territory')
    end_ms = require_int(body, 'end_ms', 100, 120000)
    enabled = require_bool(body, 'enabled')
    owner = require_text(body, 'owner')
    takes = takes_module.read_live(conn, require_text(body, 'takes', limit=80))
    if takes is None:
        raise BusinessError("Unavailable takes reference", code="stale_reference")
    outcome = derive(conn, territory, end_ms, enabled, owner, takes)
    record = {
        'territory': territory,
        'end_ms': end_ms,
        'enabled': enabled,
        'owner': owner,
        'takes_ref': takes["ref"],
        'takes_revision': takes["revision"],
        **outcome,
    }
    save(conn, reference, observed + 1, 0, source, observed or None, record)
    return dict(current(conn, reference))


def save(conn, reference, revision, withdrawn, source, prior, record):
    conn.execute(
        "INSERT INTO licenses_revisions (ref, revision, withdrawn, source, prior, territory, end_ms, enabled, owner, valid_mode, licensed_end, takes_ref, takes_revision) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (reference, revision, withdrawn, source, prior, *(record[k] for k in (
            'territory',
            'end_ms',
            'enabled',
            'owner',
            'valid_mode',
            'licensed_end',
            'takes_ref',
            'takes_revision',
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
        "SELECT * FROM licenses_revisions WHERE ref=? AND revision<? ORDER BY revision DESC LIMIT ?",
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
        "SELECT ref FROM licenses_current WHERE ref>? AND withdrawn=0 ORDER BY ref",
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
