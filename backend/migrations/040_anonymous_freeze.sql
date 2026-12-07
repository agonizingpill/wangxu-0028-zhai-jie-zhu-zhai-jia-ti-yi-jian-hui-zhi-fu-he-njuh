CREATE TABLE released_canvass_statements (
    canvass_code text PRIMARY KEY REFERENCES elevator_canvasses(code),
    statement_ref text NOT NULL UNIQUE,
    estimate_id bigint NOT NULL,
    revision integer NOT NULL,
    totals jsonb NOT NULL CHECK (jsonb_typeof(totals)='object'),
    issued_by text NOT NULL REFERENCES users(username),
    issued_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (canvass_code,estimate_id) REFERENCES participation_estimates(canvass_code,id)
);
