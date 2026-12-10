CREATE TABLE characters_revisions (
    ref TEXT NOT NULL CHECK(length(ref) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK(revision > 0),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK(withdrawn IN (0,1)),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    prior INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 400),
lineage TEXT NOT NULL CHECK(length(lineage) BETWEEN 1 AND 400),
role_type TEXT NOT NULL CHECK(length(role_type) BETWEEN 1 AND 400),
credit_line TEXT NOT NULL,
type_verified INTEGER NOT NULL CHECK (type_verified IN (0,1)),
    PRIMARY KEY (ref, revision),
    CHECK (prior IS NULL OR prior = revision - 1),
    FOREIGN KEY (ref, prior) REFERENCES characters_revisions (ref, revision)
);
CREATE INDEX characters_unwithdrawn_reference ON characters_revisions (ref, revision DESC)
    WHERE withdrawn=0;
CREATE INDEX characters_by_timestamp ON characters_revisions (recorded_at, ref, revision);
CREATE VIEW characters_current AS
    SELECT r.* FROM characters_revisions AS r
    WHERE r.revision = (
        SELECT MAX(v.revision) FROM characters_revisions AS v WHERE v.ref=r.ref
    );
