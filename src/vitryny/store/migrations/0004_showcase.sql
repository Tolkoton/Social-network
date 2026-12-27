-- Вітрини, passkey людей і разові доступи програм (Docs/architecture.md, «Таблиці в Cloud SQL»).
-- showcase: номер a-… і стан (active). passkey: лише відкритий ключ (COSE) і лічильник; credential_id — base64url,
-- у журнал не йде. token: sha256 разового рядка, не сам рядок; kind без CHECK (міграції лише додають):
-- code — картка 11, access і refresh — картка 12, інші — пізніші. Скільки діє — від created_at, вирішує auth.
CREATE TABLE showcase (
    id text PRIMARY KEY,
    created_at timestamptz NOT NULL,
    state text NOT NULL
);

CREATE TABLE passkey (
    credential_id text PRIMARY KEY,
    showcase text NOT NULL REFERENCES showcase,
    public_key bytea NOT NULL,
    sign_count bigint NOT NULL,
    created_at timestamptz NOT NULL
);

CREATE TABLE token (
    hash text PRIMARY KEY,
    kind text NOT NULL,
    showcase text REFERENCES showcase,
    client text REFERENCES client,
    resource text,
    challenge text,
    redirect_uri text,
    created_at timestamptz NOT NULL,
    last_seen timestamptz,
    calls bigint NOT NULL DEFAULT 0,
    revoked_at timestamptz
);
