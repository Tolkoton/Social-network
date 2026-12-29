-- Постійні запити (картка 43; Docs/architecture.md, «Як працює пошук», крок 5). standing — пошук своєю карткою
-- `active` не знайшов нікого (`search/standing.py: mark`, подія card.standing): картка чекає на нові картки пари
-- виду, і `card_publish` нової картки пише подію match.found для кожної такої зі схожістю від SEARCH_FLOOR. Стан
-- картки лишається active; постійний запит живе, доки картка active (збіг його не знімає), `card_withdraw` скидає
-- standing разом зі станом. У pub.card (картка 65) стовпця немає: що людина шукала й не знайшла, сайт не показує, а
-- view, складений до цієї міграції, має стовпці свого часу.
ALTER TABLE card ADD COLUMN standing boolean NOT NULL DEFAULT false;
