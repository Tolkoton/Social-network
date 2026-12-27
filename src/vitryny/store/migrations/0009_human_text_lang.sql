-- Без кодів (картка 01b): мова тексту учасника — код групи langs (ISO 639-1), її називає agent. NULL — слова людей
-- для людей (чат, картка 53) і рядки, створені раніше.
ALTER TABLE human_text ADD COLUMN lang text NULL;
