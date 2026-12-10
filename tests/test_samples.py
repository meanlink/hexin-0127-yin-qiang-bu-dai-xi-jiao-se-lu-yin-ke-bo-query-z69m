"""Business and revision contract for 可试听样片."""
from domain import samples
from runtime.errors import BusinessError
from tests.support import BusinessCase


class SamplesTests(BusinessCase):
    kind = 'samples'

    def test_cli_demo_replays_live_revocation(self):
        from app import demo

        replay = demo()
        self.assertEqual(replay['result']['sample_mode'], 'playable')
        self.assertEqual(replay['dirty']['sample_mode'], 'blocked')
        self.assertEqual(replay['current_view']['status'], 'unavailable')

    def test_seeded_record_applies_domain_rules(self):
        row = samples.inspect(self.conn, {"ref": self.payload["ref"]}, "viewer")
        self.assertEqual(row["status"], "current")
        self.assertEqual(row["revision"], 1)
        for field, expected in {'start': 1000, 'stop': 4600, 'sample_mode': 'playable'}.items():
            self.assertEqual(row[field], expected, field)

    def test_dirty_input_domain_branch(self):
        value = samples.apply(self.conn, {**self.payload, **{'read_enabled': False}, "ref": "dirty"}, "operator")
        for field, expected in {'sample_mode': 'blocked'}.items():
            self.assertEqual(value[field], expected)

    def test_rejects_field_of_wrong_type(self):
        payload = {**self.payload, "ref": "wrong-type", 'carrier': None}
        with self.assertRaises(BusinessError) as failure:
            samples.apply(self.conn, payload, "operator")
        self.assertEqual(failure.exception.status, 400)
        self.assertIsNone(samples.current(self.conn, "wrong-type"))

    def test_stale_editor_does_not_replace_current_revision(self):
        with self.assertRaises(BusinessError) as failure:
            samples.apply(self.conn, self.payload, "operator")
        self.assertEqual(failure.exception.code, "stale_revision")
        self.assertEqual(samples.current(self.conn, self.payload["ref"])["revision"], 1)

    def test_revision_chain_retains_source_and_paginates(self):
        ref = self.payload["ref"]
        row = samples.apply(self.conn, {**self.payload, "expected_revision": 1, "source": "proof review"}, "operator")
        self.assertEqual((row["revision"], row["prior"], row["source"]), (2, 1, "proof review"))
        history = samples.history(self.conn, {"ref": ref, "before_revision": 2, "limit": 1}, "operator")
        self.assertEqual([previous["revision"] for previous in history["revisions"]], [1])
        entries = samples.available(self.conn, {"limit": 1}, "viewer")
        self.assertEqual(entries["after"], ref)
        self.assertFalse(samples.available(self.conn, {"after": ref}, "viewer")["entries"])

    def test_withdrawal_closes_reference_and_erases_public_fields(self):
        ref = self.payload["ref"]
        result = samples.withdraw(self.conn, {"ref": ref, "expected_revision": 1, "reason": "source withdrawn"}, "admin")
        self.assertEqual(result["revision"], 2)
        self.assertEqual(samples.inspect(self.conn, {"ref": ref}, "viewer")["status"], "unavailable")
        self.assertEqual(samples.available(self.conn, {}, "viewer")["entries"], [])
        with self.assertRaises(BusinessError) as failure:
            samples.apply(self.conn, {**self.payload, "expected_revision": 2}, "operator")
        self.assertEqual(failure.exception.code, "withdrawn")

    def test_stale_parent_hides_derived_record(self):
        from domain import licenses
        reference = self.payload['licenses']
        licenses.withdraw(self.conn, {"ref": reference, "expected_revision": 1, "reason": "field correction"}, "admin")
        inspected = samples.inspect(self.conn, {"ref": self.payload["ref"]}, "viewer")
        self.assertEqual(inspected, {"ref": self.payload["ref"], "revision": 1, "status": "unavailable"})
        self.assertEqual(samples.available(self.conn, {}, "viewer")["entries"], [])

    def test_live_domain_outcome(self):
        from domain import voice_catalogue

        result = voice_catalogue.search(self.conn, {'character': '灯伯', 'territory': '馆内', 'spoken': '风灯', 'pitch_hz': 150, 'rasp': 57, 'cadence': 108}, "viewer")
        for field, expected in {'status': 'playable'}.items():
            self.assertEqual(result[field], expected, field)

    def test_live_dirty_request(self):
        from domain import voice_catalogue

        result = voice_catalogue.search(self.conn, {'character': '灯伯', 'territory': '线上', 'spoken': '风灯', 'pitch_hz': 150}, "viewer")
        for field, expected in {'status': 'no_playable_match', 'matches': []}.items():
            self.assertEqual(result[field], expected, field)

    def test_source_change_for_live_command(self):
        from domain import voice_catalogue
        from domain.seed import MODULES, samples

        first_name = next(iter(MODULES))
        source = MODULES[first_name]
        reference = samples()[first_name]["ref"]
        source.withdraw(self.conn, {"ref": reference, "expected_revision": 1, "reason": "retracted"}, "admin")
        result = voice_catalogue.search(self.conn, {'character': '灯伯', 'territory': '馆内', 'spoken': '风灯', 'pitch_hz': 150, 'rasp': 57, 'cadence': 108}, "viewer")
        self.assertNotEqual(result, {'status': 'playable'})
        self.assertNotEqual(result['status'], 'playable')

    def test_relicensed_short_clip_rechecks_old_issued_tickets(self):
        from domain import licenses, voice_catalogue
        from domain.seed import samples as fixtures
        body = {'sample':'sample-lantern','territory':'馆内','from_ms':1800,'until_ms':4200}
        token = voice_catalogue.issue(self.conn, body, 'operator')['ticket']
        small = voice_catalogue.issue(self.conn, {**body,'until_ms':2400}, 'operator')['ticket']
        self.assertEqual(voice_catalogue.verify(self.conn, {'ticket':token}, 'viewer')['status'], 'playable')
        new_cap = {**fixtures()['licenses'],'expected_revision':1,'end_ms':2700}
        licenses.apply(self.conn, new_cap, 'admin')
        blocked = voice_catalogue.verify(self.conn, {'ticket':token}, 'viewer')
        self.assertEqual(blocked, {'status':'invalid','reason':'authorization_window_changed'})
        narrow = voice_catalogue.verify(self.conn, {'ticket':small}, 'viewer')
        self.assertEqual((narrow['status'],narrow['clip_ms']), ('playable',[1800,2400]))
        self.assertEqual(narrow['license_revision'], 2)

    def test_ticket_does_not_outlive_its_territory(self):
        from domain.voice_catalogue import issue
        body = {'sample':'sample-lantern','territory':'线上','from_ms':1800,'until_ms':4200}
        with self.assertRaises(BusinessError) as failure:
            issue(self.conn, body, 'operator')
        self.assertEqual(failure.exception.code, 'clip_outside_window')
