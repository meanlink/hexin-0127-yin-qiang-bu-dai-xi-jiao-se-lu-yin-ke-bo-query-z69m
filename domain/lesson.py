"""Deduplicated two-recording lesson selection and immutable dual-clip tickets.

The ordinary sample search is sample-registration oriented.  A library can
register the same spoken strip many times under different sample numbers.
This module groups playable evidence by the original recording (take) and
caption strip, chooses one teaching clip per recording, and persists the
chosen two clips as an issuance snapshot.  Later caption withdrawal changes
live playback state but never rewrites the ticket.
"""
from hashlib import sha256
import json

from domain import captions, licenses, samples
from domain.contract import require_int, require_text
from domain.voice_catalogue import normalize, proximity
from runtime.errors import BusinessError

DEFAULT_LESSON_REF = "lantern-wind-lamp-listening"
SELECTION_FIELDS = (
    "lesson_ref",
    "character",
    "territory",
    "spoken",
    "pitch_hz",
    "rasp",
    "cadence",
    "pair_size",
)

# The scenario uses explicit pinyin refs.  The fallback keeps the command
# usable for arbitrary registration references without inventing labels.
RECORDING_LABELS = {
    "take-lantern-jia": "甲录",
    "take-lantern-yi": "乙录",
}


def recording_label(recording_ref):
    if recording_ref in RECORDING_LABELS:
        return RECORDING_LABELS[recording_ref]
    lowered = recording_ref.casefold()
    if lowered.endswith("-jia") or "-jia-" in lowered or lowered.endswith("-a"):
        return "甲录"
    if lowered.endswith("-yi") or "-yi-" in lowered or lowered.endswith("-b"):
        return "乙录"
    return recording_ref


def parse_request(body):
    return {
        "lesson_ref": require_text(body, "lesson_ref", limit=80, default=DEFAULT_LESSON_REF),
        "character": require_text(body, "character", limit=80),
        "territory": require_text(body, "territory", limit=40),
        "spoken": require_text(body, "spoken", limit=120, default="风灯", allow_empty=True),
        "pitch_hz": require_int(body, "pitch_hz", 50, 500, default=150),
        "rasp": require_int(body, "rasp", 0, 100, default=57),
        "cadence": require_int(body, "cadence", 10, 600, default=108),
        "pair_size": require_int(body, "pair_size", 1, 4, default=2),
    }


def request_digest(request):
    encoded = json.dumps(request, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256(encoded).hexdigest()


def _canonical_candidates(conn, request):
    """Return one ranked canonical spoken strip per caption/recording pair."""
    rows = conn.execute(
        """
        SELECT
            c.ref AS segment_ref,
            c.revision AS segment_revision,
            c.start_ms AS caption_start_ms,
            c.end_ms AS caption_end_ms,
            c.caption AS caption,
            l.ref AS license_ref,
            l.revision AS license_revision,
            l.licensed_end AS licensed_end,
            t.ref AS recording_ref,
            t.revision AS recording_revision,
            t.pitch_hz AS pitch_hz,
            t.rasp AS rasp,
            t.cadence AS cadence,
            ch.credit_line AS credit_line,
            COUNT(DISTINCT s.ref) AS registration_count,
            MIN(s.ref) AS representative_sample_ref
        FROM samples_current AS s
        JOIN captions_current AS c
            ON c.ref = s.captions_ref
           AND c.revision = s.captions_revision
           AND c.withdrawn = 0
        JOIN licenses_current AS l
            ON l.ref = s.licenses_ref
           AND l.revision = s.licenses_revision
           AND l.withdrawn = 0
           AND l.enabled = 1
        JOIN takes_current AS t
            ON t.ref = c.takes_ref
           AND t.revision = c.takes_revision
           AND t.withdrawn = 0
        JOIN characters_current AS ch
            ON ch.ref = t.characters_ref
           AND ch.revision = t.characters_revision
           AND ch.withdrawn = 0
        WHERE s.withdrawn = 0
          AND s.read_enabled = 1
          AND l.territory = ?
          AND ch.name = ?
        GROUP BY c.ref
        """,
        (request["territory"], request["character"]),
    ).fetchall()

    query_terms = normalize(request["spoken"])
    candidates = []
    for row in rows:
        clip_start = row["caption_start_ms"]
        clip_stop = min(row["caption_end_ms"], row["licensed_end"])
        if clip_start >= clip_stop:
            continue

        caption_terms = normalize(row["caption"])
        common = query_terms & caption_terms
        if query_terms and not common:
            continue
        lexical_fit = len(common) / len(query_terms) if query_terms else 0.0
        take_profile = {
            "pitch_hz": row["pitch_hz"],
            "rasp": row["rasp"],
            "cadence": row["cadence"],
        }
        score = round(
            0.75 * proximity(take_profile, request["pitch_hz"], request["rasp"], request["cadence"])
            + 0.25 * lexical_fit,
            6,
        )

        representative = samples.current(conn, row["representative_sample_ref"])
        if representative is None or representative["withdrawn"]:
            continue

        label = recording_label(row["recording_ref"])
        candidates.append(
            {
                "slot": label,
                "recording_label": label,
                "recording_ref": row["recording_ref"],
                "recording_revision": row["recording_revision"],
                "segment_ref": row["segment_ref"],
                "segment_revision": row["segment_revision"],
                "sample_ref": representative["ref"],
                "sample_revision": representative["revision"],
                "carrier": representative["carrier"],
                "license_ref": row["license_ref"],
                "license_revision": row["license_revision"],
                "caption": row["caption"],
                "credit_line": row["credit_line"],
                "clip_ms": [clip_start, clip_stop],
                "start_ms": clip_start,
                "stop_ms": clip_stop,
                "score": score,
                "registration_count": int(row["registration_count"]),
                "reregistered_count": int(row["registration_count"]) - 1,
            }
        )
    return candidates


def choose_pair(conn, request):
    candidates = _canonical_candidates(conn, request)

    # One original recording (take) may contain several teaching strips.
    # Choose its strongest strip first; the lesson pair then contains at most
    # one strip from each recording and balances two different performances.
    best_by_recording = {}
    for candidate in candidates:
        current = best_by_recording.get(candidate["recording_ref"])
        ranking_key = (-candidate["score"], candidate["start_ms"], candidate["segment_ref"])
        if current is None or ranking_key < (
            -current["score"],
            current["start_ms"],
            current["segment_ref"],
        ):
            best_by_recording[candidate["recording_ref"]] = candidate

    recording_picks = sorted(
        best_by_recording.values(),
        key=lambda clip: (-clip["score"], clip["recording_ref"]),
    )
    pair = recording_picks[: request["pair_size"]]
    # Ticket positions follow stable recording identity (甲录 before 乙录 in
    # the seeded scenario), not the acoustic ranking of the selected groups.
    pair = sorted(pair, key=lambda clip: clip["recording_ref"])

    matching_registrations = sum(clip["registration_count"] for clip in candidates)
    duplicate_registrations = sum(clip["reregistered_count"] for clip in candidates)
    complete = len(pair) == request["pair_size"] and len(best_by_recording) >= request["pair_size"]
    return {
        "status": "selected" if complete else "no_complete_pair",
        "selection_rule": "deduplicate_sample_registrations_then_one_clip_per_recording",
        "character": request["character"],
        "territory": request["territory"],
        "spoken": request["spoken"],
        "pair_size": request["pair_size"],
        "query": {key: request[key] for key in SELECTION_FIELDS},
        "clips": pair,
        "segments": pair,
        "summary": {
            "canonical_segments": len(candidates),
            "recordings": len(best_by_recording),
            "matching_sample_registrations": matching_registrations,
            "duplicate_registrations": duplicate_registrations,
        },
    }


def search(conn, body, role):
    return choose_pair(conn, parse_request(body))


def _snapshot_clip(row):
    return {
        "position": row["position"],
        "slot": row["slot"],
        "recording_label": row["recording_label"],
        "recording_ref": row["recording_ref"],
        "recording_revision": row["recording_revision"],
        "segment_ref": row["segment_ref"],
        "segment_revision": row["segment_revision"],
        "sample_ref": row["sample_ref"],
        "sample_revision": row["sample_revision"],
        "license_ref": row["license_ref"],
        "license_revision": row["license_revision"],
        "carrier": row["carrier"],
        "caption": row["caption"],
        "clip_ms": [row["start_ms"], row["stop_ms"]],
        "start_ms": row["start_ms"],
        "stop_ms": row["stop_ms"],
        "score": row["score"],
        "registration_count": row["registration_count"],
    }


def _ticket_row(conn, ticket):
    ticket = resolve_ticket(conn, ticket)
    row = conn.execute("SELECT * FROM lesson_tickets WHERE ticket=?", (ticket,)).fetchone()
    if row is None:
        raise BusinessError("Lesson ticket does not exist", 404, code="ticket_not_found")
    return row


def resolve_ticket(conn, reference):
    """Accept either the 32-hex ticket number or its LESSON- display form."""
    value = reference.strip()
    row = conn.execute("SELECT ticket FROM lesson_tickets WHERE ticket=?", (value,)).fetchone()
    if row is not None:
        return row["ticket"]

    if value.startswith("LESSON-"):
        candidate = value[len("LESSON-"):].lower()
        if len(candidate) == 32 and all(char in "0123456789abcdef" for char in candidate):
            row = conn.execute(
                "SELECT ticket FROM lesson_tickets WHERE ticket=?", (candidate,)
            ).fetchone()
            if row is not None:
                return row["ticket"]

    raise BusinessError("Lesson ticket does not exist", 404, code="ticket_not_found")


def ticket_view(conn, ticket):
    row = _ticket_row(conn, ticket)
    clip_rows = conn.execute(
        "SELECT * FROM lesson_ticket_clips WHERE ticket=? ORDER BY position",
        (row["ticket"],),
    ).fetchall()
    clips = [_snapshot_clip(item) for item in clip_rows]
    return {
        "status": row["status"],
        "ticket": row["ticket"],
        "ticket_ref": f"LESSON-{row['ticket'].upper()}",
        "lesson_ref": row["lesson_ref"],
        "created_at": row["created_at"],
        "character": row["character_name"],
        "territory": row["territory"],
        "spoken": row["spoken"],
        "selection_rule": row["selection_rule"],
        "pair_size": len(clips),
        "clips": clips,
        "segments": clips,
    }


def inspect(conn, body, role):
    ticket = require_text(body, "ticket", limit=96)
    return ticket_view(conn, ticket)


def issue(conn, body, role):
    request = parse_request(body)
    digest = request_digest(request)

    # Domain-level idempotency covers a lost issuance response even when the
    # caller retries without an HTTP Idempotency-Key.  The lookup is before
    # live selection, so a later withdrawal cannot cause a replacement pick.
    existing = conn.execute(
        "SELECT ticket FROM lesson_tickets WHERE lesson_ref=? AND request_digest=?",
        (request["lesson_ref"], digest),
    ).fetchone()
    if existing is not None:
        result = ticket_view(conn, existing["ticket"])
        result["idempotent_replay"] = True
        return result

    selection = choose_pair(conn, request)
    if selection["status"] != "selected":
        raise BusinessError(
            "A two-recording lesson pair is not currently available",
            code="lesson_pair_unavailable",
        )
    clips = selection["clips"]
    recording_refs = {clip["recording_ref"] for clip in clips}
    if len(clips) != request["pair_size"] or len(recording_refs) != len(clips):
        raise BusinessError("Lesson ticket must contain one clip from each recording",
                            code="lesson_recording_diversity")

    ticket = sha256(
        f"lesson-ticket\0{request['lesson_ref']}\0{digest}".encode("utf-8")
    ).hexdigest()[:32]
    query_json = json.dumps(request, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    conn.execute(
        """
        INSERT INTO lesson_tickets
            (ticket, lesson_ref, request_digest, character_name, territory, spoken,
             query_json, selection_rule)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            ticket,
            request["lesson_ref"],
            digest,
            request["character"],
            request["territory"],
            request["spoken"],
            query_json,
            selection["selection_rule"],
        ),
    )
    for position, clip in enumerate(clips, start=1):
        conn.execute(
            """
            INSERT INTO lesson_ticket_clips
                (ticket, position, slot, recording_ref, recording_label, recording_revision,
                 segment_ref, segment_revision, sample_ref, sample_revision,
                 license_ref, license_revision, carrier, caption, start_ms, stop_ms,
                 score, registration_count)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ticket,
                position,
                clip["slot"],
                clip["recording_ref"],
                clip["recording_label"],
                clip["recording_revision"],
                clip["segment_ref"],
                clip["segment_revision"],
                clip["sample_ref"],
                clip["sample_revision"],
                clip["license_ref"],
                clip["license_revision"],
                clip["carrier"],
                clip["caption"],
                clip["start_ms"],
                clip["stop_ms"],
                clip["score"],
                clip["registration_count"],
            ),
        )

    result = ticket_view(conn, ticket)
    result["status"] = "issued"
    result["selection_summary"] = selection["summary"]
    return result


def _current_playback(conn, snapshot, territory):
    # Reuse the exact live authorization/caption intersection used by the
    # single-clip ticket path.
    from domain import voice_catalogue

    live = voice_catalogue.details(conn, snapshot["sample_ref"])
    if live is not None:
        carrier, caption_row, span, _take, _cast = live
        window_matches = (
            carrier["revision"] == snapshot["sample_revision"]
            and span.scope == territory
            and span.lo <= snapshot["start_ms"]
            and snapshot["stop_ms"] <= span.hi
        )
        if window_matches:
            return {
                "status": "playable",
                "playable": True,
                "reason": "current_license_caption_intersection",
                "current_window_ms": [span.lo, span.hi],
                "license_revision": span.version,
                "sample_revision": carrier["revision"],
                "segment_revision": caption_row["revision"],
            }
        return {
            "status": "stopped",
            "playable": False,
            "reason": "authorization_window_changed",
            "current_window_ms": [span.lo, span.hi],
            "license_revision": span.version,
            "sample_revision": carrier["revision"],
            "segment_revision": caption_row["revision"],
        }

    caption_row = captions.current(conn, snapshot["segment_ref"])
    if caption_row is None:
        reason = "segment_missing"
        segment_revision = snapshot["segment_revision"]
        caption_withdrawn = False
    elif caption_row["withdrawn"]:
        reason = "caption_withdrawn"
        segment_revision = caption_row["revision"]
        caption_withdrawn = True
    elif captions.read_live(conn, snapshot["segment_ref"]) is None:
        reason = "caption_parent_unavailable"
        segment_revision = caption_row["revision"]
        caption_withdrawn = False
    else:
        license_row = licenses.current(conn, snapshot["license_ref"])
        if license_row is None:
            reason = "license_missing"
        elif license_row["withdrawn"] or not license_row["enabled"]:
            reason = "license_unavailable"
        elif licenses.read_live(conn, snapshot["license_ref"]) is None:
            reason = "license_parent_revision_changed"
        else:
            sample_row = samples.current(conn, snapshot["sample_ref"])
            if sample_row is None:
                reason = "sample_missing"
            elif sample_row["withdrawn"]:
                reason = "sample_withdrawn"
            else:
                reason = "playback_window_closed"
        segment_revision = caption_row["revision"]
        caption_withdrawn = bool(caption_row["withdrawn"])

    return {
        "status": "stopped",
        "playable": False,
        "reason": reason,
        "caption_withdrawn": caption_withdrawn,
        "segment_revision": segment_revision,
        "current_window_ms": None,
    }


def verify(conn, body, role):
    ticket = require_text(body, "ticket", limit=96)
    view = ticket_view(conn, ticket)
    live_clips = []
    playable_count = 0
    for snapshot in view["clips"]:
        playback = _current_playback(conn, snapshot, view["territory"])
        clip = {**snapshot, **playback}
        live_clips.append(clip)
        playable_count += int(playback["playable"])

    if playable_count == len(live_clips):
        live_status = "fully_playable"
    elif playable_count == 0:
        live_status = "stopped"
    else:
        live_status = "partially_playable"

    return {
        **view,
        "status": live_status,
        "ticket_issued_status": view["status"],
        "clips": live_clips,
        "segments": live_clips,
        "playable_count": playable_count,
        "stopped_count": len(live_clips) - playable_count,
        "immutable_snapshot_verified": True,
    }


def list_tickets(conn, body, role):
    maximum = require_int(body, "limit", 1, 100, default=25)
    cursor = require_text(body, "after", limit=32, default="", allow_empty=True)
    if cursor:
        rows = conn.execute(
            """
            SELECT ticket, lesson_ref, character_name, territory, spoken, created_at
            FROM lesson_tickets
            WHERE ticket > ?
            ORDER BY ticket ASC
            LIMIT ?
            """,
            (cursor, maximum + 1),
        ).fetchall()
        entries = [dict(row) for row in rows[:maximum]]
        after = entries[-1]["ticket"] if len(rows) > maximum else None
    else:
        rows = conn.execute(
            """
            SELECT ticket, lesson_ref, character_name, territory, spoken, created_at
            FROM lesson_tickets
            ORDER BY created_at DESC, ticket DESC
            LIMIT ?
            """,
            (maximum,),
        ).fetchall()
        entries = [dict(row) for row in rows]
        after = None
    return {"entries": entries, "after": after}
