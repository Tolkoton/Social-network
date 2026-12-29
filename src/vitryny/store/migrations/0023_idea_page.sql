-- Ідеї сторінками і зняття ідей canary (картка 76; Docs/architecture.md, «Tools для agents»).

-- Стан withdrawn — ідею знято від імені вітрини, що її додала (`workshop/withdraw.py`, подія idea.withdrawn): так
-- canary знімає свої ідеї наприкінці прогону. `ideas` і сайт її не показують, `topics` не рахує. DELETE немає.
ALTER TABLE idea DROP CONSTRAINT idea_state_check;
ALTER TABLE idea ADD CONSTRAINT idea_state_check
    CHECK (state IN ('open', 'voting', 'accepted', 'declined', 'withdrawn'));

-- Сторінки `ideas`: курсор складає сервер, як у `search_page` (0016). hash — sha256 рядка `next` (32 байти
-- base64url, `ids.secret()`); showcase — вітрина, що читала (курсор лише для неї); topic і state — відбір першої
-- сторінки (NULL — без відбору); before — номер останньої ідеї попередньої сторінки: наступна бере ідеї з меншими
-- номерами, звіряючи їх з базою наново. Строку немає (картка 73).
CREATE TABLE idea_page (
    hash text PRIMARY KEY,
    showcase text NOT NULL REFERENCES showcase,
    topic text NULL REFERENCES topic,
    state text NULL,
    before int NOT NULL,
    created_at timestamptz NOT NULL
);

-- Події, після яких сторінка теми Майстерні інша: ще idea.withdrawn (тема — codes[1]). Стовпці — ті самі, що дала
-- 0020.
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
WHERE e.type IN ('text.erased', 'showcase.deleted');
