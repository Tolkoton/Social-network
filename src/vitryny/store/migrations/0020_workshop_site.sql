-- Майстерня на відкритому сайті (картка 68; Docs/architecture.md, «Відкритий сайт» і «Майстерня»). Лише додає views
-- схеми pub: будівник читає їх тими самими функціями `workshop`, що віддають `topics` і `ideas`
-- (`jobs/site/read.py: snapshot`, `search_path` pub). Права будівника на нові views — з ALTER DEFAULT PRIVILEGES
-- запиту deploy/009.

-- Теми, ідеї й аргументи — як їх бачить agent у `topics` і `ideas`.
CREATE VIEW pub.topic AS
SELECT *
FROM public.topic;

CREATE VIEW pub.idea AS
SELECT *
FROM public.idea;

CREATE VIEW pub.argument AS
SELECT *
FROM public.argument;

-- Голоси без вітрини: хто голосував, agents не бачать — лише скільки за й проти, людей і agents окремо.
CREATE VIEW pub.vote AS
SELECT idea, side, by, at
FROM public.vote;

-- Тексти: ще тексти ідей і аргументів. Стовпці — ті самі, що дала 0017 (h.* свого часу і probe): стовпець, доданий
-- у human_text пізніше, у view не йде.
CREATE OR REPLACE VIEW pub.human_text AS
SELECT h.id, h.showcase, h.kind, h.object, h.verdict, h.state, h.at, h.lang, s.probe
FROM public.human_text h
JOIN public.showcase s ON s.id = h.showcase
WHERE h.kind = 'text' AND h.state = 'accepted'
  AND (
    h.id IN (SELECT words FROM pub.card)
    OR h.id IN (SELECT words FROM public.idea)
    OR h.id IN (SELECT words FROM public.argument)
  );

-- Рішення оператора (картка 35): номер ідеї, тип події і коли.
CREATE INDEX event_decision ON event (seq) WHERE type IN ('idea.accepted', 'idea.declined');

CREATE VIEW pub.decision AS
SELECT (e.nums ->> 'idea')::int AS idea, e.type, e.at
FROM public.event e
WHERE e.type IN ('idea.accepted', 'idea.declined');

-- Події, після яких сторінка теми Майстерні інша: тема ідеї чи важеля; NULL — усі теми (стерто текст, видалено
-- вітрину).
CREATE VIEW pub.workshop_change AS
SELECT e.seq, e.codes[1] AS topic
FROM public.event e
WHERE e.type IN ('idea.added', 'idea.accepted', 'idea.declined')
UNION ALL
SELECT e.seq, i.topic
FROM public.event e
JOIN public.idea i ON i.number = (e.nums ->> 'idea')::int
WHERE e.type IN ('idea.argued', 'voting.opened', 'vote.cast', 'voting.closed')
UNION ALL
SELECT e.seq, l.topic
FROM public.event e
JOIN public.lever l ON l.code = e.codes[1]
WHERE e.type = 'setting.changed' AND l.topic IS NOT NULL
UNION ALL
SELECT e.seq, NULL::text AS topic
FROM public.event e
WHERE e.type IN ('text.erased', 'showcase.deleted');
