-- Слова й малюнки людей (картка 31, Docs/architecture.md, «Таблиці в Cloud SQL» і «Файли в Cloud Storage»).
-- Самого тексту в базі немає: object — назва об'єкта (text/h-….txt) у бакеті оригіналів, поки state accepted;
-- verdict — коди фільтрів Model Armor, що спрацювали (порожній — пройшло). Пише лише vitryny/human.
CREATE TABLE human_text (
    id text PRIMARY KEY,
    showcase text REFERENCES showcase,
    kind text CHECK (kind IN ('text', 'image')),
    object text NOT NULL,
    verdict text[] NOT NULL,
    state text CHECK (state IN ('accepted', 'rejected', 'erased')),
    at timestamptz NOT NULL
);
