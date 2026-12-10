CREATE TABLE captions_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    start_ms INTEGER NOT NULL CHECK (start_ms BETWEEN 0 AND 120000),
end_ms INTEGER NOT NULL CHECK (end_ms BETWEEN 1 AND 120000),
caption TEXT NOT NULL CHECK(length(caption) BETWEEN 1 AND 400),
caption_span INTEGER NOT NULL CHECK (caption_span BETWEEN 1 AND 120000),
evidence_type TEXT NOT NULL,
takes_ref TEXT NOT NULL,
takes_revision INTEGER NOT NULL,
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES captions_revisions (ref, revision),
FOREIGN KEY (takes_ref,takes_revision) REFERENCES takes_revisions (ref, revision)
);
CREATE INDEX captions_unwithdrawn_reference ON captions_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX captions_by_timestamp ON captions_revisions (recorded_at, ref, revision);
CREATE VIEW captions_current AS
    SELECT r.* FROM captions_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM captions_revisions AS v WHERE v.ref=r.ref
    );
