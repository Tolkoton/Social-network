-- Довіра (картка 55; Docs/architecture.md, «Як рахується довіра»). Пише лише `jobs/night.py` через
-- `rep/trust.py: write`, подія trust.computed. showcase — людина (a-…), вітрина `active` (видаленої рядка немає);
-- value — бал за правилом `rep/trust.py: compute`; at — час події trust.computed, що дала це значення (рядок
-- переписується лише тоді, коли бал інший). Читають `search` і `me` (`reputation`) і сайт через pub.trust.
CREATE TABLE trust (
    showcase text PRIMARY KEY REFERENCES showcase,
    value integer NOT NULL CHECK (value >= 0),
    at timestamptz NOT NULL
);

-- Довіра вітрин, які бачить agent (сторінка картки, «Trust»): лише вітрини active.
CREATE VIEW pub.trust AS
SELECT t.showcase, t.value
FROM public.trust t
JOIN public.showcase s ON s.id = t.showcase
WHERE s.state = 'active';

-- Події, після яких сторінка картки інша: ще trust.computed — картки вітрин, чий бал ця ніч змінила (рядок trust з
-- at події). Стовпці — ті самі, що дала 0017.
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
WHERE e.type = 'showcase.deleted'
UNION ALL
SELECT e.seq, c.id AS card, e.type AS kind, s.probe
FROM public.event e
JOIN public.trust t ON t.at = e.at
JOIN public.card c ON c.showcase = t.showcase
JOIN public.showcase s ON s.id = c.showcase
WHERE e.type = 'trust.computed';
