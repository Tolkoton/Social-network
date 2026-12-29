-- Чат людей під passkey (картка 53; Docs/architecture.md, «Що відкриває token, а що passkey» і «Таблиці в Cloud
-- SQL»). Пише лише `meet/chat.py`: повідомлення — подія chat.posted. request — запит `accepted`, у якому пишуть;
-- showcase — автор, одна з двох вітрин запиту; human_text — номер h- слів, які пропустив Model Armor (призначення
-- `words`: без мови, сам текст — у Cloud Storage, читає лише human для сторінки). Agents рядків не читають: жодна
-- tool сюди не ходить (.importlinter), `inbox` дає лише посилання на сторінку. Схеми `pub` таблиця не має.
CREATE TABLE chat_message (
    id bigserial PRIMARY KEY,
    request text NOT NULL REFERENCES request,
    showcase text NOT NULL REFERENCES showcase,
    human_text text NOT NULL UNIQUE REFERENCES human_text,
    at timestamptz NOT NULL
);
CREATE INDEX chat_message_request ON chat_message (request, id);
