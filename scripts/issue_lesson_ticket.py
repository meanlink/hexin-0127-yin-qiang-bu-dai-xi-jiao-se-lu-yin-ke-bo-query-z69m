#!/usr/bin/env python3
"""Issue the 灯伯「风灯」双段试听签 and replay the post-issuance withdrawal.

This is the operational record for the requested lesson.  It seeds the exact
256-sample scenario, benchmarks 40 deduplicated selection calls, issues one
immutable two-clip ticket, applies the late caption withdrawal, retries the
lost issuance response with the same idempotency key, and writes a receipt.

Run from the repository root:

    python3 scripts/issue_lesson_ticket.py \
        --database data/lesson.sqlite3 \
        --receipt data/lesson-ticket-receipt.json
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from domain import captions
from domain.lesson_scenario import (
    IDEMPOTENCY_KEY,
    LESSON_REF,
    QUERY,
    WITHDRAWN_CAPTION_REF,
    WITHDRAW_REASON,
    seed_lesson,
)
from runtime import dispatch
from runtime.storage import transaction


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default=str(ROOT / "data" / "service.sqlite3"))
    parser.add_argument("--receipt", default=str(ROOT / "data" / "lesson-ticket-receipt.json"))
    parser.add_argument("--calls", type=int, default=40)
    parser.add_argument("--threshold-ms", type=float, default=8.0)
    parser.add_argument("--required-fast-calls", type=int, default=38)
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete the target SQLite database and its WAL files before replaying",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    database = Path(args.database)
    receipt_path = Path(args.receipt)
    database.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.parent.mkdir(parents=True, exist_ok=True)

    if args.reset:
        for suffix in ("", "-wal", "-shm"):
            artifact = Path(str(database) + suffix)
            if artifact.exists():
                artifact.unlink()

    issue_body = {"lesson_ref": LESSON_REF, **QUERY}
    search_body = dict(QUERY, lesson_ref=LESSON_REF)

    with transaction(database) as conn:
        seed_summary = seed_lesson(conn)

    # Warm the Python import/cache path, then measure the command interface.
    dispatch.invoke("select-lesson-pair", search_body, "viewer", str(database))
    timings_ms = []
    selection = None
    for _ in range(args.calls):
        started = time.perf_counter()
        selection = dispatch.invoke(
            "select-lesson-pair", search_body, "viewer", str(database)
        )
        timings_ms.append((time.perf_counter() - started) * 1000)

    fast_calls = sum(duration < args.threshold_ms for duration in timings_ms)
    ordered = sorted(timings_ms)
    performance = {
        "calls": args.calls,
        "threshold_ms": args.threshold_ms,
        "fast_calls": fast_calls,
        "required_fast_calls": args.required_fast_calls,
        "meets_requirement": fast_calls >= args.required_fast_calls,
        "min_ms": round(ordered[0], 3),
        "median_ms": round(ordered[len(ordered) // 2], 3),
        "p95_ms": round(ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))], 3),
        "max_ms": round(ordered[-1], 3),
        "timings_ms": [round(value, 3) for value in timings_ms],
    }

    issuance = dispatch.invoke(
        "issue-lesson-ticket",
        issue_body,
        "operator",
        str(database),
        IDEMPOTENCY_KEY,
    )
    ticket = issuance["ticket"]

    # The late corrected-caption withdrawal arrives after签发.  It withdraws
    # exactly the 甲录 opening strip selected on the ticket.  Go through the
    # same admin command/dispatch path as the HTTP/CLI operator interface.
    with transaction(database, write=False) as conn:
        current_caption = captions.current(conn, WITHDRAWN_CAPTION_REF)
        expected_revision = (
            current_caption["revision"]
            if current_caption is not None and current_caption["withdrawn"]
            else 1
        )
    withdrawal = dispatch.invoke(
        "withdraw-caption-strip",
        {
            "ref": WITHDRAWN_CAPTION_REF,
            "expected_revision": expected_revision,
            "reason": WITHDRAW_REASON,
        },
        "admin",
        str(database),
    )

    # The issuance acknowledgement was lost; retry with the same key/body.
    # The persisted reply/domain ticket returns the original signed pair.
    retry = dispatch.invoke(
        "issue-lesson-ticket",
        issue_body,
        "operator",
        str(database),
        IDEMPOTENCY_KEY,
    )
    inspection = dispatch.invoke(
        "inspect-lesson-ticket", {"ticket": ticket}, "viewer", str(database)
    )
    verification = dispatch.invoke(
        "verify-lesson-ticket", {"ticket": ticket}, "viewer", str(database)
    )

    with transaction(database, write=False) as conn:
        ticket_count = conn.execute("SELECT COUNT(*) FROM lesson_tickets").fetchone()[0]
        clip_count = conn.execute("SELECT COUNT(*) FROM lesson_ticket_clips").fetchone()[0]
        ticket_rows = [
            dict(row)
            for row in conn.execute(
                "SELECT ticket, lesson_ref, status, created_at FROM lesson_tickets ORDER BY created_at"
            )
        ]

    receipt = {
        "lesson_ref": LESSON_REF,
        "ticket": ticket,
        "ticket_ref": issuance.get("ticket_ref"),
        "database": str(database),
        "seed_summary": seed_summary,
        "selection_before_withdrawal": selection,
        "performance": performance,
        "issuance": issuance,
        "withdrawal": withdrawal,
        "retry_after_withdrawal": {
            "ticket": retry["ticket"],
            "same_ticket": retry["ticket"] == ticket,
            "clips": retry["clips"],
        },
        "inspection": inspection,
        "verification": verification,
        "persistence_counts": {
            "lesson_tickets": ticket_count,
            "lesson_ticket_clips": clip_count,
            "ticket_rows": ticket_rows,
        },
    }
    receipt_path.write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=False) + "\n",
        encoding="utf-8",
    )

    summary = {
        "ticket": ticket,
        "ticket_ref": issuance.get("ticket_ref"),
        "receipt": str(receipt_path),
        "selected": [
            {
                "slot": clip["slot"],
                "recording_ref": clip["recording_ref"],
                "segment_ref": clip["segment_ref"],
                "sample_ref": clip["sample_ref"],
                "clip_ms": clip["clip_ms"],
            }
            for clip in inspection["clips"]
        ],
        "verification_status": verification["status"],
        "clip_statuses": [
            {"slot": clip["slot"], "status": clip["status"], "reason": clip.get("reason")}
            for clip in verification["clips"]
        ],
        "performance": {
            "fast_calls": performance["fast_calls"],
            "calls": performance["calls"],
            "median_ms": performance["median_ms"],
            "max_ms": performance["max_ms"],
            "meets_requirement": performance["meets_requirement"],
        },
        "same_ticket_on_retry": retry["ticket"] == ticket,
        "ticket_count": ticket_count,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if performance["meets_requirement"] and retry["ticket"] == ticket else 1


if __name__ == "__main__":
    raise SystemExit(main())
