-- Налаштування (картка 23, Docs/architecture.md, «Важелі є налаштуваннями»; Docs/levers.md). topic і lever пише лише
-- засів `settings/seed.py` з `settings/start.py`: код ніколи не перейменовується, змінити можна назву, тему, межі й
-- вибори. lever.topic NULL — «не міняється в Майстерні». kind number — ціле в lo..hi; choice — один із choices.
-- setting — версії значення важеля; чинне — найбільша version. value — ціле (number) чи код вибору (choice);
-- by — seed чи operator; idea — номер ідеї Майстерні, коли зміну вмикає вона. Пише лише `settings` і засів,
-- кожна версія — подія setting.changed.
CREATE TABLE topic (
    code text PRIMARY KEY,
    label text NOT NULL
);

CREATE TABLE lever (
    code text PRIMARY KEY,
    topic text NULL REFERENCES topic,
    label text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('number', 'choice')),
    lo int,
    hi int,
    choices text[]
);

CREATE TABLE setting (
    lever text REFERENCES lever,
    version int,
    value jsonb NOT NULL,
    by text NOT NULL,
    idea int NULL,
    at timestamptz NOT NULL,
    PRIMARY KEY (lever, version)
);
