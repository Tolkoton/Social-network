-- Зняття оператором (картка 69; Docs/architecture.md, «Видалення, скарги й закон»). Стан removed — картку зняв
-- оператор (`vn cards remove`, `cards/remove.py`, подія card.removed); removed_for — причина: illegal, terms чи age
-- (для інших станів — NULL). Текст знятої картки стерто (`human/erase.py`, подія text.erased).
ALTER TABLE card DROP CONSTRAINT card_state_check;
ALTER TABLE card ADD CONSTRAINT card_state_check CHECK (state IN ('active', 'withdrawn', 'expired', 'removed'));
ALTER TABLE card ADD COLUMN removed_for text NULL CHECK (removed_for IN ('illegal', 'terms', 'age'));
ALTER TABLE card ADD CONSTRAINT card_removed_for CHECK ((state = 'removed') = (removed_for IS NOT NULL));

-- Події, після яких сторінка картки інша: ще card.removed (стовпці — ті самі, що дала 0017).
CREATE OR REPLACE VIEW pub.change AS
SELECT e.seq, r.card, e.type AS kind, coalesce(s.probe, false) AS probe
FROM public.event e
CROSS JOIN LATERAL unnest(e.refs) AS r(card)
LEFT JOIN public.card c ON c.id = r.card
LEFT JOIN public.showcase s ON s.id = c.showcase
WHERE e.type IN ('card.published', 'card.withdrawn', 'card.expired', 'card.removed') AND r.card LIKE 'c-%'
UNION ALL
SELECT e.seq, c.id AS card, e.type AS kind, s.probe
FROM public.event e
JOIN public.card c ON c.showcase = e.showcase
JOIN public.showcase s ON s.id = c.showcase
WHERE e.type = 'showcase.deleted';

-- Події, після яких сторінка теми Майстерні інша: ще text.removed (оператор стер текст ідеї чи аргументу; поруч —
-- text.erased, що вже перескладає всі теми). Стовпці — ті самі, що дала 0020.
CREATE OR REPLACE VIEW pub.workshop_change AS
SELECT e.seq, e.codes[1] AS topic
FROM public.event e
WHERE e.type IN ('idea.added', 'idea.accepted', 'idea.declined')
UNION ALL
SELECT e.seq, i.topic
FROM public.event e
JOIN public.idea i ON i.number = (e.nums ->> 'idea')::int
WHERE e.type IN ('idea.argued', 'voting.opened', 'vote.cast', 'voting.closed', 'text.removed')
UNION ALL
SELECT e.seq, l.topic
FROM public.event e
JOIN public.lever l ON l.code = e.codes[1]
WHERE e.type = 'setting.changed' AND l.topic IS NOT NULL
UNION ALL
SELECT e.seq, NULL::text AS topic
FROM public.event e
WHERE e.type IN ('text.erased', 'showcase.deleted');
