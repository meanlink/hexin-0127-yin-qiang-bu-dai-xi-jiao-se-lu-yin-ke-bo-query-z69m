CREATE TABLE samples_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    carrier TEXT NOT NULL CHECK(length(carrier) BETWEEN 1 AND 400),
read_enabled INTEGER NOT NULL CHECK (read_enabled IN (0,1)),
start INTEGER NOT NULL CHECK (start BETWEEN 0 AND 120000),
stop INTEGER NOT NULL CHECK (stop BETWEEN 0 AND 120000),
sample_mode TEXT NOT NULL,
licenses_ref TEXT NOT NULL,
licenses_revision INTEGER NOT NULL,
captions_ref TEXT NOT NULL,
captions_revision INTEGER NOT NULL,
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES samples_revisions (ref, revision),
FOREIGN KEY (licenses_ref,licenses_revision) REFERENCES licenses_revisions (ref, revision),
FOREIGN KEY (captions_ref,captions_revision) REFERENCES captions_revisions (ref, revision)
);
CREATE INDEX samples_unwithdrawn_reference ON samples_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX samples_by_timestamp ON samples_revisions (recorded_at, ref, revision);
CREATE VIEW samples_current AS
    SELECT r.* FROM samples_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM samples_revisions AS v WHERE v.ref=r.ref
    );


CREATE TABLE voice_clip_tickets (
    ticket TEXT PRIMARY KEY CHECK(length(ticket)=32),
    sample TEXT NOT NULL,
    territory TEXT NOT NULL,
    lo INTEGER NOT NULL CHECK(lo>=0),
    hi INTEGER NOT NULL CHECK(hi>lo),
    license_revision INTEGER NOT NULL,
    sample_revision INTEGER NOT NULL,
    FOREIGN KEY(sample,sample_revision) REFERENCES samples_revisions(ref,revision)
);
CREATE INDEX voice_clip_samples ON voice_clip_tickets(sample,territory);
