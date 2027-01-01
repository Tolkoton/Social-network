-- Злиття двійника (картка 89; Docs/architecture.md, «Підключені акаунти»). Пише лише `auth/merge.py`, подія
-- showcase.merged. Стан вітрини merged (у showcase.state CHECK немає — дозволено й так): вітрину B злито у вітрину A,
-- merged_into — номер A (для інших станів — NULL). Номер B лишається в `showcase`, тож нова вітрина його не візьме.
-- Усе, що мало стовпець вітрини B, тепер має A: account_link, passkey, token, human_text, card, subscription, idea,
-- argument, vote, request, chat_message, confirmation, search_page, idea_page. trust B лишається до ночі
-- (`rep/trust.py` рахує лише active; pub.trust — теж).
ALTER TABLE showcase ADD COLUMN merged_into text NULL REFERENCES showcase;

-- Події, після яких сторінка картки інша: ще showcase.merged — усі картки вітрини A (з ними й ті, що прийшли з B:
-- у них тепер інша вітрина й довіра). Стовпці — ті самі, що дала 0017.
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
WHERE e.type IN ('showcase.deleted', 'showcase.merged')
UNION ALL
SELECT e.seq, c.id AS card, e.type AS kind, s.probe
FROM public.event e
JOIN public.trust t ON t.at = e.at
JOIN public.card c ON c.showcase = t.showcase
JOIN public.showcase s ON s.id = c.showcase
WHERE e.type = 'trust.computed';

-- Події, після яких сторінка теми Майстерні інша: ще showcase.merged (голоси й аргументи вітрини B тепер A, подвійні
-- прибрано — усі теми). Стовпці — ті самі, що дала 0020.
CREATE OR REPLACE VIEW pub.workshop_change AS
SELECT e.seq, e.codes[1] AS topic
FROM public.event e
WHERE e.type IN ('idea.added', 'idea.accepted', 'idea.declined', 'idea.withdrawn')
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
WHERE e.type IN ('text.erased', 'showcase.deleted', 'showcase.merged');
