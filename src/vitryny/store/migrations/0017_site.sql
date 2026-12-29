-- Відкритий сайт (картка 65; Docs/architecture.md, «Відкритий сайт» і «Як складаються сторінки»).
--
-- Схема pub — те, що бачить будь-який agent: views під назвами таблиць public, бо їх читає той самий код продукту
-- (`human/member.py: member_text`, `vocab.label`) з `search_path` pub (`jobs/site/read.py: snapshot`). Будівник
-- сайту (`vitryny-pub`, IAM-користувач бази) має права лише на pub і site, у public — жодної таблиці; views читають
-- public з правами власника (vitryny). Новий стовпець під view pub — тим самим комітом CREATE OR REPLACE VIEW.
-- probe — перевірочна вітрина (картка 42): будівник при викладці бере лише NOT probe.
--
-- Схема site — що викладено на Firebase Hosting: кеш будівника, не стан мережі (replay її не звіряє). Пише лише
-- `jobs/site/run.py`.

CREATE SCHEMA pub;
CREATE SCHEMA site;

-- Картки, строк яких минає між двома запусками будівника (`pub.expiry`).
CREATE INDEX card_expires ON card (expires_at);

-- Картки, які бачить agent: active, строк не минув, вітрина active.
CREATE VIEW pub.card AS
SELECT c.*, s.probe
FROM public.card c
JOIN public.showcase s ON s.id = c.showcase
WHERE c.state = 'active' AND c.expires_at > now() AND s.state = 'active';

-- Тексти цих карток: лише вид text, лише accepted.
CREATE VIEW pub.human_text AS
SELECT h.*, s.probe
FROM public.human_text h
JOIN public.showcase s ON s.id = h.showcase
WHERE h.kind = 'text' AND h.state = 'accepted' AND h.id IN (SELECT words FROM pub.card);

-- Наші назви кодів, які стоять на сторінках: види, мови, країни.
CREATE VIEW pub.code AS
SELECT *
FROM public.code
WHERE grp IN ('kinds', 'langs', 'countries');

-- Найбільший seq журналу; порожній журнал — 0.
CREATE VIEW pub.head AS
SELECT coalesce(max(seq), 0)::bigint AS seq
FROM public.event;

-- Події, після яких сторінка картки інша: картка з refs (card.published, card.withdrawn, card.expired) і картки
-- вітрини (showcase.deleted). kind — тип події.
CREATE VIEW pub.change AS
SELECT e.seq, r.card, e.type AS kind, coalesce(s.probe, false) AS probe
FROM public.event e
CROSS JOIN LATERAL unnest(e.refs) AS r(card)
LEFT JOIN public.card c ON c.id = r.card
LEFT JOIN public.showcase s ON s.id = c.showcase
WHERE e.type IN ('card.published', 'card.withdrawn', 'card.expired') AND r.card LIKE 'c-%'
UNION ALL
SELECT e.seq, c.id AS card, e.type AS kind, s.probe
FROM public.event e
JOIN public.card c ON c.showcase = e.showcase
JOIN public.showcase s ON s.id = c.showcase
WHERE e.type = 'showcase.deleted';

-- Строки карток active: будівник прибирає ті, чий expires_at минув від минулого запуску.
CREATE VIEW pub.expiry AS
SELECT c.id AS card, c.kind, c.expires_at, s.probe
FROM public.card c
JOIN public.showcase s ON s.id = c.showcase
WHERE c.state = 'active';

-- Викладені файли: шлях без .html (`/p/c-…`, `/404`, `/site.css`), sha256 gzip файла, картки, з яких складено,
-- правило robots сторінки і дата зміни (lastmod).
CREATE TABLE site.page (
    path text PRIMARY KEY,
    hash text NOT NULL,
    cards text[] NOT NULL,
    robots text NOT NULL CHECK (robots IN ('index', 'noindex')),
    lastmod date NOT NULL
);
CREATE INDEX page_cards ON site.page USING GIN (cards);

-- Один рядок: курсор журналу (seq), час і день запуску, версія Hosting у випуску, SITE_URL і SITE_INDEX, з якими
-- складено, і RENDER коду будівника (`jobs/site/render.py`), що склав сайт.
CREATE TABLE site.run (
    one boolean PRIMARY KEY DEFAULT true CHECK (one),
    seq bigint NOT NULL,
    at timestamptz NOT NULL,
    day date NOT NULL,
    version text NOT NULL,
    url text NOT NULL,
    indexed boolean NOT NULL,
    render int NULL
);
