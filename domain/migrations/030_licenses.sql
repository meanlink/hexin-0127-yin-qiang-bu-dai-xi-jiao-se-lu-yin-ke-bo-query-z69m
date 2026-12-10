CREATE TABLE licenses_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    territory TEXT NOT NULL CHECK(length(territory) BETWEEN 1 AND 400),
end_ms INTEGER NOT NULL CHECK (end_ms BETWEEN 100 AND 120000),
enabled INTEGER NOT NULL CHECK (enabled IN (0,1)),
owner TEXT NOT NULL CHECK(length(owner) BETWEEN 1 AND 400),
valid_mode TEXT NOT NULL,
licensed_end INTEGER NOT NULL CHECK (licensed_end BETWEEN 0 AND 120000),
takes_ref TEXT NOT NULL,
takes_revision INTEGER NOT NULL,
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES licenses_revisions (ref, revision),
FOREIGN KEY (takes_ref,takes_revision) REFERENCES takes_revisions (ref, revision)
);
CREATE INDEX licenses_unwithdrawn_reference ON licenses_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX licenses_by_timestamp ON licenses_revisions (recorded_at, ref, revision);
CREATE VIEW licenses_current AS
    SELECT r.* FROM licenses_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM licenses_revisions AS v WHERE v.ref=r.ref
    );
