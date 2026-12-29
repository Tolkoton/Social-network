-- Підсумок знайомства (картка 54; Docs/architecture.md, «Tools для agents» і «Як рахується репутація»). Пише лише
-- `meet/confirm.py`: підтвердження — подія request.confirmed. request — запит `accepted`, showcase — сторона, що
-- підтверджує (одна з двох вітрин запиту, кожна — раз). met — чи знайомство відбулося (`yes` — true). words — h-
-- підсумку вільним текстом, який пропустив Model Armor (призначення `reason`; немає — NULL). liked — сторона
-- вподобала другу (лише з met). Коли підтвердили обидві: обидві `yes` — стан запиту `confirmed` і подія
-- acquaintance.confirmed (і acquaintance.liked на кожен лайк), інакше — `closed`. Схеми `pub` таблиця не має.
ALTER TABLE request DROP CONSTRAINT request_state_check;
ALTER TABLE request ADD CONSTRAINT request_state_check
    CHECK (state IN ('pending', 'accepted', 'declined', 'confirmed', 'closed'));

CREATE TABLE confirmation (
    request text NOT NULL REFERENCES request,
    showcase text NOT NULL REFERENCES showcase,
    met boolean NOT NULL,
    words text NULL UNIQUE REFERENCES human_text,
    liked boolean NOT NULL DEFAULT false,
    at timestamptz NOT NULL,
    PRIMARY KEY (request, showcase),
    CHECK (met OR NOT liked)
);
