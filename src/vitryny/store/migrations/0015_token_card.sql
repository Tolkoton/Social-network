-- Посилання на сторінку оригіналу картки (картка 40; Docs/architecture.md, «Як людина бачить чужі малюнки»):
-- token kind view — sha256 рядка з `/v/РЯДОК`, вітрина й програма, що попросили посилання (`view_link`), і картка.
-- Строку не має: без сесії passkey сторінка нічого не відкриває. В інших kind — NULL.
ALTER TABLE token ADD COLUMN card text NULL REFERENCES card;
