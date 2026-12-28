-- Картки вітрин (картка 39; Docs/architecture.md, «З чого складається картка»). Пише лише `cards/`: публікація —
-- подія card.published, зняття — card.withdrawn. words — номер h- тексту людини, який пропустив Model Armor (сам
-- текст — у Cloud Storage, читає лише human); lang — мова тексту (код групи langs, ISO 639-1), langs — мови людини,
-- country — код країни (ISO 3166-1 alpha-2) чи NULL. term — строк у днях, який дала людина (`CARD_TERMS`);
-- expires_at = created_at + term днів. Стан expired ставить пізніша картка; тут — active і withdrawn.
CREATE TABLE card (
    id text PRIMARY KEY,
    showcase text NOT NULL REFERENCES showcase,
    kind text NOT NULL,
    words text NOT NULL REFERENCES human_text,
    lang text NOT NULL,
    langs text[] NOT NULL CHECK (cardinality(langs) >= 1),
    country text NULL,
    term int NOT NULL,
    created_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    state text NOT NULL CHECK (state IN ('active', 'withdrawn', 'expired'))
);
CREATE INDEX card_showcase ON card (showcase, created_at DESC);
