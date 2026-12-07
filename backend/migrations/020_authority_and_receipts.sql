CREATE TABLE proxy_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    canvass_code text NOT NULL,
    unit_ref text NOT NULL,
    authorization_ref text NOT NULL UNIQUE,
    revoked boolean NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (canvass_code,unit_ref) REFERENCES residential_units(canvass_code,unit_ref),
    UNIQUE (canvass_code,unit_ref,id)
);
CREATE INDEX proxy_events_by_unit ON proxy_events(canvass_code,unit_ref,id DESC);

CREATE TABLE canvass_receipts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    canvass_code text NOT NULL,
    unit_ref text NOT NULL,
    claim_ref text NOT NULL UNIQUE,
    sentiment text NOT NULL CHECK (sentiment IN ('support','oppose','abstain')),
    proxy_event bigint,
    recorded_by text NOT NULL REFERENCES users(username),
    recorded_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (canvass_code,unit_ref) REFERENCES residential_units(canvass_code,unit_ref),
    FOREIGN KEY (canvass_code,unit_ref,proxy_event) REFERENCES proxy_events(canvass_code,unit_ref,id)
);
CREATE INDEX canvass_receipts_by_unit ON canvass_receipts(canvass_code,unit_ref,id DESC);
