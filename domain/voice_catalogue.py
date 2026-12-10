"""Search puppet vocal style and revalidate subtitle-bound clip tickets."""
from dataclasses import dataclass
from hashlib import sha256
from math import sqrt
import re
import unicodedata

from domain import captions, characters, licenses, samples, takes
from domain.contract import require_int, require_text
from runtime.errors import BusinessError


@dataclass(frozen=True)
class Span:
    lo: int
    hi: int
    scope: str
    version: int


def normalize(text):
    text = unicodedata.normalize('NFKC', text.casefold())
    return set(re.findall(r'[a-z0-9]+|[\u3400-\u9fff]', text))


def overlap(row, permission, caption):
    if (not row['read_enabled'] or not permission['enabled'] or permission['takes_ref'] != caption['takes_ref']):
        return None
    left = caption['start_ms']
    right = min(caption['end_ms'], permission['licensed_end'])
    if left >= right:
        return None
    return Span(left, right, permission['territory'], permission['revision'])


def details(conn, identity):
    row = samples.current(conn, identity)
    if row is None or row['withdrawn']:
        return None
    permission = licenses.read_live(conn, row['licenses_ref'])
    caption = captions.read_live(conn, row['captions_ref'])
    if permission is None or caption is None:
        return None
    clip = overlap(row, permission, caption)
    if clip is None:
        return None
    take = takes.read_live(conn, permission['takes_ref'])
    cast = characters.read_live(conn, take['characters_ref'])
    return row, caption, clip, take, cast


def proximity(take, pitch, rasp, cadence):
    differences = ((take['pitch_hz'] - pitch) / 80, (take['rasp'] - rasp) / 30,
                   (take['cadence'] - cadence) / 75)
    distance = sqrt(sum(component * component for component in differences))
    return 1.0 / (1.0 + distance)


def search(conn, body, role):
    role_name = require_text(body, 'character', limit=80)
    scope = require_text(body, 'territory', limit=40)
    query = normalize(require_text(body, 'spoken', default='', allow_empty=True))
    pitch = require_int(body, 'pitch_hz', 50, 500, default=150)
    rasp = require_int(body, 'rasp', 0, 100, default=57)
    cadence = require_int(body, 'cadence', 10, 600, default=108)
    limit = require_int(body, 'limit', 1, 20, default=5)
    choices = []
    for ref in conn.execute('SELECT ref FROM samples_current WHERE read_enabled=1 ORDER BY ref'):
        result = details(conn, ref['ref'])
        if result is None:
            continue
        record, caption, span, take, cast = result
        if span.scope != scope or cast['name'] != role_name:
            continue
        common = query & normalize(caption['caption'])
        if query and not common:
            continue
        tie = len(common) / len(query) if query else 0
        rank = round(0.75 * proximity(take, pitch, rasp, cadence) + 0.25 * tie, 6)
        choices.append((rank, record['ref'], caption, span, cast))
    choices.sort(key=lambda item: (-item[0], item[1]))
    return {'status': 'playable' if choices else 'no_playable_match',
            'matches': [{'sample': ref, 'attribution': cast['credit_line'], 'clip_ms': [span.lo, span.hi],
                         'license_revision': span.version, 'caption': cap['caption'], 'style_score': score}
                        for score, ref, cap, span, cast in choices[:limit]]}


def issue(conn, body, role):
    identity = require_text(body, 'sample', limit=80)
    territory = require_text(body, 'territory', limit=40)
    lower = require_int(body, 'from_ms', 0, 120000)
    upper = require_int(body, 'until_ms', 1, 120000)
    result = details(conn, identity)
    if result is None or result[2].scope != territory or not result[2].lo <= lower < upper <= result[2].hi:
        raise BusinessError('Requested preview exceeds the current license-caption intersection', code='clip_outside_window')
    carrier, _, scope, _, _ = result
    token = sha256(f'{identity}\0{territory}\0{lower}\0{upper}\0{scope.version}'.encode()).hexdigest()[:32]
    conn.execute('INSERT OR IGNORE INTO voice_clip_tickets VALUES(?,?,?,?,?,?,?)',
                 (token, identity, territory, lower, upper, scope.version, carrier['revision']))
    return {'status': 'issued', 'ticket': token, 'until_ms': upper, 'license_revision': scope.version}


def verify(conn, body, role):
    ticket = require_text(body, 'ticket', limit=32)
    existing = conn.execute('SELECT * FROM voice_clip_tickets WHERE ticket=?', (ticket,)).fetchone()
    if existing is None:
        return {'status': 'invalid', 'reason': 'unknown_ticket'}
    result = details(conn, existing['sample'])
    if result is None:
        return {'status': 'invalid', 'reason': 'authorization_unavailable'}
    carrier, _, scope, _, _ = result
    if (carrier['revision'] != existing['sample_revision'] or scope.scope != existing['territory']
            or not scope.lo <= existing['lo'] < existing['hi'] <= scope.hi):
        return {'status': 'invalid', 'reason': 'authorization_window_changed'}
    return {'status': 'playable', 'carrier': carrier['carrier'], 'clip_ms': [existing['lo'], existing['hi']],
            'license_revision': scope.version}
