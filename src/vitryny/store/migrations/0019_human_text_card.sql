-- Малюнки людини на картці (картка 44; Docs/architecture.md, «Файли в Cloud Storage»): рядок human_text kind image
-- несе картку c-…, до якої його додано (`upload_link` і PUT /u/…, чи форма сторінки /v/…). Для текстів — NULL.
-- Token kind upload — одноразова адреса /u/РЯДОК: стовпець card з міграції 0015, revoked_at — коли її витратив
-- перший PUT.
ALTER TABLE human_text ADD COLUMN card text NULL REFERENCES card;
