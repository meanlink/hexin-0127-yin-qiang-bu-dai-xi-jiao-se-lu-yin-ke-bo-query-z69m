"""Acceptance tests for the 灯伯风灯 two-clip listening ticket."""
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from domain import captions, lesson
from domain.lesson_scenario import (
    DUPLICATE_REREGISTRATIONS,
    IDEMPOTENCY_KEY,
    LESSON_REF,
    QUERY,
    WITHDRAWN_CAPTION_REF,
    WITHDRAW_REASON,
    seed_lesson,
)
from runtime import dispatch
from runtime.storage import transaction


ISSUE_BODY = {
    "lesson_ref": LESSON_REF,
    **QUERY,
}


class LessonTicketTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "lesson.sqlite3"
        self.context = transaction(self.path)
        self.conn = self.context.__enter__()
        self.summary = seed_lesson(self.conn)

    def tearDown(self):
        self.context.__exit__(None, None, None)

    def test_scenario_registers_exactly_256_samples_with_253_reregistrations(self):
        self.assertEqual(self.summary["sample_registrations"], 256)
        self.assertEqual(self.summary["duplicate_reregistrations"], 253)
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM samples_current").fetchone()[0],
            256,
        )
        self.assertEqual(
            self.conn.execute(
                "SELECT COUNT(*) FROM samples_current WHERE ref LIKE 'sample-lantern-jia-open-rereg-%'"
            ).fetchone()[0],
            DUPLICATE_REREGISTRATIONS,
        )
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM captions_current").fetchone()[0],
            3,
        )
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM takes_current").fetchone()[0],
            2,
        )

    def test_selection_collapses_same_strip_and_covers_both_recordings(self):
        result = lesson.search(self.conn, QUERY, "viewer")

        self.assertEqual(result["status"], "selected")
        self.assertEqual(
            [clip["recording_ref"] for clip in result["clips"]],
            ["take-lantern-jia", "take-lantern-yi"],
        )
        self.assertEqual(
            [clip["segment_ref"] for clip in result["clips"]],
            ["caption-lantern-jia-open", "caption-lantern-yi-open"],
        )
        self.assertEqual(
            [clip["sample_ref"] for clip in result["clips"]],
            ["sample-lantern-jia-open", "sample-lantern-yi-open"],
        )
        self.assertEqual(
            [clip["clip_ms"] for clip in result["clips"]],
            [[800, 2600], [1200, 3600]],
        )
        self.assertEqual(
            result["summary"],
            {
                "canonical_segments": 3,
                "recordings": 2,
                "matching_sample_registrations": 256,
                "duplicate_registrations": 253,
            },
        )
        # The duplicated 甲开场 registration count is exposed on its canonical pick.
        jia = result["clips"][0]
        self.assertEqual(jia["registration_count"], 254)
        self.assertEqual(jia["reregistered_count"], 253)

    def test_repeated_selection_is_deterministic_and_meets_8ms_budget(self):
        first = lesson.search(self.conn, QUERY, "viewer")
        elapsed_ms = []
        for _ in range(40):
            started = time.perf_counter()
            current = lesson.search(self.conn, QUERY, "viewer")
            elapsed_ms.append((time.perf_counter() - started) * 1000)
            self.assertEqual(current["clips"], first["clips"])

        self.assertGreaterEqual(sum(duration < 8 for duration in elapsed_ms), 38)

    def test_ticket_snapshot_survives_late_caption_withdrawal_and_retry(self):
        issued = lesson.issue(self.conn, ISSUE_BODY, "operator")
        ticket = issued["ticket"]
        self.assertEqual(len(ticket), 32)
        self.assertEqual(
            [(clip["slot"], clip["clip_ms"]) for clip in issued["clips"]],
            [("甲录", [800, 2600]), ("乙录", [1200, 3600])],
        )

        # A lost response and retry with the same semantic request is idempotent.
        retried = lesson.issue(self.conn, ISSUE_BODY, "operator")
        self.assertEqual(retried["ticket"], ticket)
        self.assertTrue(retried["idempotent_replay"])
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM lesson_tickets").fetchone()[0], 1
        )
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM lesson_ticket_clips").fetchone()[0], 2
        )

        captions.withdraw(
            self.conn,
            {
                "ref": WITHDRAWN_CAPTION_REF,
                "expected_revision": 1,
                "reason": WITHDRAW_REASON,
            },
            "admin",
        )

        inspected = lesson.inspect(self.conn, {"ticket": ticket}, "viewer")
        alias = f"LESSON-{ticket.upper()}"
        aliased = lesson.inspect(self.conn, {"ticket": alias}, "viewer")
        self.assertEqual(aliased["ticket"], ticket)
        self.assertEqual(
            [(clip["segment_ref"], clip["start_ms"], clip["stop_ms"]) for clip in inspected["clips"]],
            [
                ("caption-lantern-jia-open", 800, 2600),
                ("caption-lantern-yi-open", 1200, 3600),
            ],
        )

        verified = lesson.verify(self.conn, {"ticket": ticket}, "viewer")
        self.assertEqual(verified["status"], "partially_playable")
        self.assertEqual(verified["playable_count"], 1)
        self.assertEqual(verified["stopped_count"], 1)
        jia, yi = verified["clips"]
        self.assertEqual((jia["status"], jia["reason"]), ("stopped", "caption_withdrawn"))
        self.assertFalse(jia["playable"])
        self.assertEqual((yi["status"], yi["reason"]), ("playable", "current_license_caption_intersection"))
        self.assertTrue(yi["playable"])
        self.assertEqual(yi["clip_ms"], [1200, 3600])

        # Retrying the lost issuance after the withdrawal returns the original
        # ticket; it must not reselect 甲收尾 as a replacement.
        replay_after_withdrawal = lesson.issue(self.conn, ISSUE_BODY, "operator")
        self.assertEqual(replay_after_withdrawal["ticket"], ticket)
        self.assertEqual(
            [clip["segment_ref"] for clip in replay_after_withdrawal["clips"]],
            ["caption-lantern-jia-open", "caption-lantern-yi-open"],
        )
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM lesson_tickets").fetchone()[0], 1
        )

    def test_dispatch_idempotency_key_replays_stored_issuance(self):
        path = Path(self.directory.name) / "dispatch.sqlite3"
        with transaction(path) as conn:
            seed_lesson(conn)

        first = dispatch.invoke(
            "issue-lesson-ticket", ISSUE_BODY, "operator", str(path), IDEMPOTENCY_KEY
        )
        ticket = first["ticket"]
        second = dispatch.invoke(
            "issue-lesson-ticket", ISSUE_BODY, "operator", str(path), IDEMPOTENCY_KEY
        )
        self.assertEqual(second["ticket"], ticket)

        with transaction(path) as conn:
            captions.withdraw(
                conn,
                {"ref": WITHDRAWN_CAPTION_REF, "expected_revision": 1, "reason": WITHDRAW_REASON},
                "admin",
            )

        retried = dispatch.invoke(
            "issue-lesson-ticket", ISSUE_BODY, "operator", str(path), IDEMPOTENCY_KEY
        )
        self.assertEqual(retried["ticket"], ticket)
        self.assertEqual(
            [clip["segment_ref"] for clip in retried["clips"]],
            ["caption-lantern-jia-open", "caption-lantern-yi-open"],
        )
        checked = dispatch.invoke(
            "verify-lesson-ticket", {"ticket": ticket}, "viewer", str(path)
        )
        self.assertEqual(checked["status"], "partially_playable")
        self.assertEqual(
            [(clip["slot"], clip["status"]) for clip in checked["clips"]],
            [("甲录", "stopped"), ("乙录", "playable")],
        )


if __name__ == "__main__":
    unittest.main()
