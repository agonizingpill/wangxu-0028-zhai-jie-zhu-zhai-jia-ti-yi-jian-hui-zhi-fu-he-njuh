-- Reviewer role, dual receipts (direct visit / relative proxy), historical
-- endorsement-overturn cases and the household review workflow.
ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check;
ALTER TABLE users ADD CONSTRAINT users_role_check
    CHECK (role IN ('admin','operator','viewer','reviewer'));

-- The same authorization_ref may reappear on its own revocation event, so the
-- original global UNIQUE constraint is narrowed to one row per event identity.
ALTER TABLE proxy_events DROP CONSTRAINT IF EXISTS proxy_events_authorization_ref_key;
ALTER TABLE proxy_events ADD CONSTRAINT proxy_events_ref_event_uniq
    UNIQUE (authorization_ref, id);
ALTER TABLE proxy_events ADD COLUMN IF NOT EXISTS submitter_ref text;
ALTER TABLE proxy_events ADD COLUMN IF NOT EXISTS submitter_name text;
ALTER TABLE proxy_events ADD COLUMN IF NOT EXISTS relationship text;

ALTER TABLE canvass_receipts ADD COLUMN IF NOT EXISTS entry_kind text
    NOT NULL DEFAULT 'direct' CHECK (entry_kind IN ('direct','proxy'));
ALTER TABLE canvass_receipts ADD COLUMN IF NOT EXISTS signer_name text;
ALTER TABLE canvass_receipts ADD COLUMN IF NOT EXISTS submitter_ref text;
ALTER TABLE canvass_receipts ADD COLUMN IF NOT EXISTS submitter_name text;
ALTER TABLE canvass_receipts ADD COLUMN IF NOT EXISTS relationship text;
UPDATE canvass_receipts
   SET entry_kind='proxy', signer_name=COALESCE(signer_name,'代签亲属')
 WHERE proxy_event IS NOT NULL;
UPDATE canvass_receipts
   SET signer_name=COALESCE(signer_name,'户主')
 WHERE proxy_event IS NULL;
ALTER TABLE canvass_receipts ALTER COLUMN signer_name SET NOT NULL;

-- Historical endorsement / overturn records brought by the reviewers.
CREATE TABLE review_history_cases (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    era_ref text NOT NULL,
    entry_kind text NOT NULL CHECK (entry_kind IN ('direct','proxy')),
    submitter_ref text,
    submitter_name text,
    result text NOT NULL CHECK (result IN ('upheld','overturned')),
    recorded_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX review_history_kind ON review_history_cases(entry_kind);
CREATE INDEX review_history_submitter
    ON review_history_cases(submitter_ref) WHERE submitter_ref IS NOT NULL;

-- Append-only adjudication ledger; (unit, request_ref) makes retries idempotent.
CREATE TABLE household_review_ledger (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    canvass_code text NOT NULL,
    unit_ref text NOT NULL,
    request_ref text NOT NULL,
    chosen_receipt_id bigint NOT NULL REFERENCES canvass_receipts(id),
    chosen_claim_ref text NOT NULL,
    entry_kind text NOT NULL CHECK (entry_kind IN ('direct','proxy')),
    sentiment text NOT NULL CHECK (sentiment IN ('support','oppose','abstain')),
    basis_note text NOT NULL,
    risk_snapshot jsonb NOT NULL CHECK (jsonb_typeof(risk_snapshot)='object'),
    reviewed_by text NOT NULL REFERENCES users(username),
    superseded boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (canvass_code,unit_ref) REFERENCES residential_units(canvass_code,unit_ref),
    UNIQUE (canvass_code,unit_ref,request_ref)
);
CREATE INDEX household_review_ledger_by_unit
    ON household_review_ledger(canvass_code,unit_ref,id DESC);

-- Exactly one current adjudication row per household.
CREATE TABLE household_reviews (
    canvass_code text NOT NULL,
    unit_ref text NOT NULL,
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','confirmed')),
    ledger_id bigint REFERENCES household_review_ledger(id),
    review_count integer NOT NULL DEFAULT 0 CHECK (review_count>=0),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (canvass_code,unit_ref),
    FOREIGN KEY (canvass_code,unit_ref) REFERENCES residential_units(canvass_code,unit_ref)
);
