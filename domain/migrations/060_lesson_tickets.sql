-- Immutable two-clip lesson tickets.  The clip rows are a签发时快照:
-- later caption withdrawal/license changes must not rewrite the ticket.
CREATE TABLE lesson_tickets (
    ticket TEXT PRIMARY KEY CHECK(length(ticket) = 32),
    lesson_ref TEXT NOT NULL CHECK(length(lesson_ref) BETWEEN 1 AND 80),
    request_digest TEXT NOT NULL CHECK(length(request_digest) = 64),
    character_name TEXT NOT NULL CHECK(length(character_name) BETWEEN 1 AND 80),
    territory TEXT NOT NULL CHECK(length(territory) BETWEEN 1 AND 40),
    spoken TEXT NOT NULL CHECK(length(spoken) BETWEEN 1 AND 120),
    query_json TEXT NOT NULL,
    selection_rule TEXT NOT NULL CHECK(length(selection_rule) BETWEEN 1 AND 200),
    status TEXT NOT NULL DEFAULT 'issued' CHECK(status IN ('issued', 'replayed')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(lesson_ref, request_digest)
);

CREATE TABLE lesson_ticket_clips (
    ticket TEXT NOT NULL REFERENCES lesson_tickets(ticket) ON DELETE CASCADE,
    position INTEGER NOT NULL CHECK(position IN (1, 2, 3, 4)),
    slot TEXT NOT NULL CHECK(length(slot) BETWEEN 1 AND 40),
    recording_ref TEXT NOT NULL CHECK(length(recording_ref) BETWEEN 1 AND 80),
    recording_label TEXT NOT NULL CHECK(length(recording_label) BETWEEN 1 AND 40),
    recording_revision INTEGER NOT NULL CHECK(recording_revision > 0),
    segment_ref TEXT NOT NULL CHECK(length(segment_ref) BETWEEN 1 AND 80),
    segment_revision INTEGER NOT NULL CHECK(segment_revision > 0),
    sample_ref TEXT NOT NULL CHECK(length(sample_ref) BETWEEN 1 AND 80),
    sample_revision INTEGER NOT NULL CHECK(sample_revision > 0),
    license_ref TEXT NOT NULL CHECK(length(license_ref) BETWEEN 1 AND 80),
    license_revision INTEGER NOT NULL CHECK(license_revision > 0),
    carrier TEXT NOT NULL CHECK(length(carrier) BETWEEN 1 AND 400),
    caption TEXT NOT NULL CHECK(length(caption) BETWEEN 1 AND 400),
    start_ms INTEGER NOT NULL CHECK(start_ms >= 0),
    stop_ms INTEGER NOT NULL CHECK(stop_ms > start_ms),
    score REAL NOT NULL CHECK(score >= 0 AND score <= 1),
    registration_count INTEGER NOT NULL CHECK(registration_count >= 1),
    PRIMARY KEY(ticket, position),
    UNIQUE(ticket, recording_ref),
    UNIQUE(ticket, segment_ref)
);

CREATE INDEX lesson_ticket_clips_recording ON lesson_ticket_clips(recording_ref);
CREATE INDEX lesson_ticket_clips_segment ON lesson_ticket_clips(segment_ref);
CREATE INDEX lesson_tickets_lesson ON lesson_tickets(lesson_ref, created_at);
