-- Програми agents: номер k-…, як представилася (dcr, cimd, key), її назва й адреси повернення.
-- name і redirect_uris — рядки програми: їх читають лише auth і сторінки для людей; у журнал, вивід сервера
-- й відповіді йде тільки id. Дозволені kind і state перевіряє auth (без CHECK: міграції лише додають).
CREATE TABLE client (
    id text PRIMARY KEY,
    kind text NOT NULL,
    name text,
    redirect_uris text[] NOT NULL DEFAULT '{}',
    cimd_url text,
    state text NOT NULL,
    created_at timestamptz NOT NULL
);
