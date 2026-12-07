CREATE TABLE previous_canvass_counts (
    code text PRIMARY KEY,
    floor_band text NOT NULL CHECK (floor_band IN ('lower','middle','upper')),
    eligible integer NOT NULL CHECK (eligible BETWEEN 1 AND 300),
    confirmed integer NOT NULL CHECK (confirmed BETWEEN 0 AND eligible)
);
CREATE TABLE participation_estimates (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    canvass_code text NOT NULL REFERENCES elevator_canvasses(code),
    revision integer NOT NULL,
    training_digest text NOT NULL CHECK (length(training_digest)=64),
    model jsonb NOT NULL CHECK (jsonb_typeof(model)='object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (canvass_code,id)
);
