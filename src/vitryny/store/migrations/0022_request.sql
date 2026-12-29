-- Запити на знайомство (картка 51; Docs/architecture.md, «Tools для agents» і «Таблиці в Cloud SQL»). Пише лише
-- `meet/`: запит — подія request.sent. Номер — r- (`base/ids.py`). from_card — своя картка відправника, to_card —
-- картка іншої вітрини; from_showcase і to_showcase — їхні вітрини (різні). words — номер h- тексту запиту, який
-- пропустив Model Armor (сам текст — у Cloud Storage, читає лише human; мова — у human_text.lang). Стани: pending,
-- далі (картка 52) accepted і declined; answered_at і answer_words (h- причини) заповнює картка 52. Строку запиту
-- немає (картка 73): своїх строків система не має.
CREATE TABLE request (
    id text PRIMARY KEY,
    from_card text NOT NULL REFERENCES card,
    to_card text NOT NULL REFERENCES card,
    from_showcase text NOT NULL REFERENCES showcase,
    to_showcase text NOT NULL REFERENCES showcase,
    words text NOT NULL REFERENCES human_text,
    state text NOT NULL CHECK (state IN ('pending', 'accepted', 'declined')),
    created_at timestamptz NOT NULL,
    answered_at timestamptz NULL,
    answer_words text NULL REFERENCES human_text,
    CHECK (from_card <> to_card AND from_showcase <> to_showcase)
);
-- Між двома картками (у будь-який бік) — щонайбільше один pending: `meet/request.py` перевіряє це під замком рядків
-- обох карток, індекс — останній захист.
CREATE UNIQUE INDEX request_pending_pair ON request (least(from_card, to_card), greatest(from_card, to_card))
    WHERE state = 'pending';
