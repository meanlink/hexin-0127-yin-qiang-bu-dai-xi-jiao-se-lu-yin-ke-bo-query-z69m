CREATE TABLE takes_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    duration_ms INTEGER NOT NULL CHECK (duration_ms BETWEEN 100 AND 120000),
pitch_hz INTEGER NOT NULL CHECK (pitch_hz BETWEEN 50 AND 500),
rasp INTEGER NOT NULL CHECK (rasp BETWEEN 0 AND 100),
cadence INTEGER NOT NULL CHECK (cadence BETWEEN 10 AND 600),
timbre TEXT NOT NULL,
key_space TEXT NOT NULL,
characters_ref TEXT NOT NULL,
characters_revision INTEGER NOT NULL,
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES takes_revisions (ref, revision),
FOREIGN KEY (characters_ref,characters_revision) REFERENCES characters_revisions (ref, revision)
);
CREATE INDEX takes_unwithdrawn_reference ON takes_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX takes_by_timestamp ON takes_revisions (recorded_at, ref, revision);
CREATE VIEW takes_current AS
    SELECT r.* FROM takes_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM takes_revisions AS v WHERE v.ref=r.ref
    );
