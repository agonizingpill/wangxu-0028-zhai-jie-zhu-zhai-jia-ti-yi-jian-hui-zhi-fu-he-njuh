CREATE TABLE elevator_canvasses (
    code text PRIMARY KEY,
    building_label text NOT NULL,
    quorum_pct integer NOT NULL CHECK (quorum_pct BETWEEN 1 AND 100),
    revision integer NOT NULL DEFAULT 0 CHECK (revision>=0)
);
CREATE TABLE residential_units (
    canvass_code text NOT NULL REFERENCES elevator_canvasses(code),
    unit_ref text NOT NULL,
    floor_no integer NOT NULL CHECK (floor_no BETWEEN 1 AND 45),
    use_kind text NOT NULL CHECK (use_kind IN ('residential','non_residential')),
    eligible boolean NOT NULL DEFAULT false,
    verified_by text REFERENCES users(username),
    PRIMARY KEY (canvass_code,unit_ref),
    CHECK (NOT eligible OR (verified_by IS NOT NULL AND use_kind='residential'))
);
