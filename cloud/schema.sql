-- One monitoring site per database. The dashboard only returns data after authentication.
CREATE SCHEMA IF NOT EXISTS oxylog;
REVOKE ALL ON SCHEMA oxylog FROM PUBLIC;

CREATE TABLE IF NOT EXISTS oxylog.records (
    source text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('sample','incident','settings')),
    key text NOT NULL,
    observed double precision NOT NULL,
    data jsonb NOT NULL,
    PRIMARY KEY (source,kind,key)
);
CREATE INDEX IF NOT EXISTS by_time ON oxylog.records(kind, observed DESC);
REVOKE ALL ON oxylog.records FROM PUBLIC;
