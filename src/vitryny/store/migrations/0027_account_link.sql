-- Підключені акаунти (картка 74; Docs/architecture.md, «Підключені акаунти»). Пише лише `auth/accounts.py`: події
-- account.linked і account.unlinked (showcase, codes: provider, key). showcase — людина (a-…); provider — github,
-- linkedin, facebook, instagram; key — HMAC-SHA256 hex від `provider:номер` секретом LINK_KEY (самого номера акаунта
-- в сервісі, імені, пошти, фото, посилання на профіль і token немає). Первинний ключ (provider, key) — один зовнішній
-- акаунт лише одній людині; унікальне (showcase, provider) — у людини один акаунт кожного сервісу. Схеми `pub`
-- таблиця не має. Разовий `state` переходу до сервісу — рядок token kind `link` (kind без CHECK, 0004).
CREATE TABLE account_link (
    showcase text NOT NULL REFERENCES showcase,
    provider text NOT NULL CHECK (provider IN ('github', 'linkedin', 'facebook', 'instagram')),
    key text NOT NULL CHECK (key ~ '^[0-9a-f]{64}$'),
    at timestamptz NOT NULL,
    PRIMARY KEY (provider, key),
    UNIQUE (showcase, provider)
);
