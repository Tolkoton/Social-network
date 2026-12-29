# 012 — стерти всі старі дані dev і почати з порожнього

**Що зробити.** Стерти все, що за два дні наробили перевірки в dev (картка 78): рядки спільної бази `vitryny` в
інстансі Cloud SQL `vitryny-dev` (її бачать і local, і dev), об'єкти шести колекцій Agent Retrieval, об'єкти обох
бакетів, файли пробних agents і passkey у `.cache/vn/`, — і почати з порожнього: міграції й засів тем, права
`vitryny-pub` як у 009 (г), новий сайт без вітрин, спільні agents `a1` і `b1`. Журнал лише дописується (UPDATE,
DELETE і TRUNCATE база відкидає), тож старе прибирають не подіями, а заново створеними таблицями.

Стирає одна команда `vn wipe` (картка 78, `ops/wipe.py`): без `--yes` лише друкує, скільки чого було б стерто; з
`--yes --at dev` — стирає в тому самому порядку:

- база — `DROP SCHEMA pub, site CASCADE` і кожна таблиця, view, sequence і функція в `public`, чий власник —
  `vitryny` (користувач з `.env`), однією транзакцією. Інстанс, база, схема `public`, її права й
  `ALTER DEFAULT PRIVILEGES` для `vitryny-run` (002 (ґ)), користувачі бази й паролі лишаються. Права `vitryny-pub`
  на `pub` і `site` зникають разом зі схемами — їх знову дає крок (г) нижче;
- Agent Retrieval — усі об'єкти колекцій `vitryny-dev-{workshop,skill,need,interest,dating,custom}`; колекції й їхні
  схеми (з полем `text`) лишаються;
- Cloud Storage — усі об'єкти бакетів `vitryny-dev-481925-vitryny-dev-quarantine` і
  `vitryny-dev-481925-vitryny-dev-originals` (`deploy/dev.toml`); бакети, права й правила лишаються;
- `.cache/vn/ПРОФІЛЬ/{agents,passkeys,pages}/*.json` у `/home/lao/projects/social-network` — token пробних програм,
  програмні passkey і cookie сесій сторінок (усі вказують на стерті вітрини). `local/signing.key` та інше лишаються.

Команда повторювана: відмовила посередині — після причини запустити `vn wipe --yes --at dev` ще раз, вона доробить
решту (стертого вже немає, `IF EXISTS`).

Межі:

- не чіпати: Model Armor, IAM, Cloud Run, Cloud Scheduler, Firebase (крім нової версії сайту з кроку (д)), git,
  Trello, `.env`, інстанс і користувачів бази, паролі; файлів проєкту не міняти — лише те, що стирає й створює
  `vn` у `.cache/vn/` (кроки (в) і (е));
- `.env`, пароля й адреси бази не друкувати;
- усі команди — з `/home/lao/projects/social-network` (там `.env` і `.cache/vn/`), гілка `small` з комітом картки 78
  (`vn wipe` уже є), в одній оболонці від кроку (а) до кінця.

```
cd /home/lao/projects/social-network
P=vitryny-dev-481925
```

### (а) Умова старту і замок викладки

Runner без картки — файла `.cache/current-card.json` немає (є — зачекати, доки зникне). Тоді взяти той самий замок,
яким cron кличе `deploy.sh` (`*/10 * * * * flock -n /home/lao/vitryny-deploy/deploy.lock …`), і тримати його до
кінця — так викладка й її `vn canary` за роботу не запустяться:

```
test ! -e .cache/current-card.json || { echo "runner з карткою — не починати"; exit 1; }
exec 9>/home/lao/vitryny-deploy/deploy.lock
flock -n 9 || { echo "викладка йде — зачекати й повторити"; exit 1; }
uv run vn wipe --help >/dev/null || { echo "vn wipe немає — потрібен коміт картки 78"; exit 1; }
```

### (б) Що буде стерто

```
uv run vn wipe --at dev
```

Друкує рядків у кожній таблиці, об'єктів у кожній колекції й бакеті, файлів у кожній теці — і два шляхи для
перевірки 404 в «Успіху»: «сторінка картки для перевірки 404» і «викладена сторінка Майстерні для перевірки 404».
Ці два шляхи записати (`CARD=…`, `STALE=…`).

На момент картки 78 (2026-12-29): база — 25 таблиць, 11 302 рядки (з них журнал `event` — 4 887); колекції —
394 об'єкти (workshop 190, skill 4, need 3, interest 49, dating 28, custom 120); бакети — 501 об'єкт (quarantine 0,
originals 501); файли `.cache/vn/` — 244 (dev: agents 3, passkeys 3; local: agents 125, passkeys 100, pages 13).

### (в) Стерти

```
uv run vn wipe --yes --at dev
```

Кожен рядок — «… — стерто», код 0.

### (г) Міграції, засів тем і права `vitryny-pub`

```
uv run vn db migrate --at dev
```

— «застосовано: 1–28» (чи до останньої міграції гілки), «тем: …», словник. Тоді права `vitryny-pub` рівно як у
009 (г), від імені `vitryny` (адресу не друкувати):

```
set -a; . /home/lao/projects/social-network/.env; set +a
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 <<'EOF'
GRANT USAGE ON SCHEMA pub, site TO "vitryny-pub@vitryny-dev-481925.iam";
GRANT SELECT ON ALL TABLES IN SCHEMA pub TO "vitryny-pub@vitryny-dev-481925.iam";
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA site TO "vitryny-pub@vitryny-dev-481925.iam";
ALTER DEFAULT PRIVILEGES FOR ROLE vitryny IN SCHEMA pub
  GRANT SELECT ON TABLES TO "vitryny-pub@vitryny-dev-481925.iam";
ALTER DEFAULT PRIVILEGES FOR ROLE vitryny IN SCHEMA site
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO "vitryny-pub@vitryny-dev-481925.iam";
EOF
psql "$DATABASE_URL" -At -c "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
  WHERE n.nspname = 'public' AND c.relkind IN ('r','p','v','m')
  AND has_table_privilege('vitryny-pub@vitryny-dev-481925.iam', c.oid, 'SELECT')"
```

Звірка — `0`. Права `vitryny-run` на таблиці `public` дають `ALTER DEFAULT PRIVILEGES` з 002 (ґ), які лишились; для
певності:

```
psql "$DATABASE_URL" -At -c "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
  WHERE n.nspname = 'public' AND c.relkind IN ('r','p')
  AND NOT has_table_privilege('vitryny-run@vitryny-dev-481925.iam', c.oid, 'SELECT,INSERT,UPDATE,DELETE')"
```

— теж `0` (не 0 — повторити GRANT з 002 (ґ) на `ALL TABLES` і `ALL SEQUENCES` у `public` і звірити ще раз).

Між (в) і цим кроком будівник `vitryny-pub` (Cloud Scheduler щохвилини) і сервер `vitryny-dev` можуть писати в лог
відмови бази — так і має бути, їх не чіпати.

### (д) Сайт

```
uv run vn site build --full --at dev
```

— «стан: released», «сторінок карток: 0».

### (е) Спільні agents `a1` і `b1` на local

```
uv run vn login new --name a1
uv run vn login new --name b1
```

— у кожного «token отримано» (вітрини перевірочні, сайт їх не бере).

Замок відпустити (`exec 9>&-` чи вийти з оболонки).

**Успіх.** Кожна з команд — з виводом:

```
uv run vn db status --at dev
uv run vn log verify --at dev
uv run vn log replay --at dev
uv run vn retrieval status --at dev
uv run vn wipe --at dev
uv run vn site get / --at dev --find 'Ideas in the Workshop'
uv run vn site get "$CARD" --at dev --find 'Page not found'
uv run vn site get "$STALE" --at dev --find 'Page not found'
```

- `db status` — усі міграції застосовані, «нові: немає», «змінені після застосування: немає», «попереду: немає»;
- `log verify` — «ланцюжок цілий»;
- `log replay` — «збіг»;
- `retrieval status` — у кожній з шести колекцій «об'єктів 0»;
- `wipe` (лише показ) — «бакети: об'єктів 0»; у файлах — лише `a1` і `b1` (local: agents 2, passkeys 2);
- `site get /` — 200 і «немає» (після картки 77 на головній блоку чисел немає; «Ideas in the Workshop: 0» — теж
  успіх);
- `site get "$CARD"` і `site get "$STALE"` — 404 і «знайдено».

**Повернути** (у `~/sonko/done/` під тією самою назвою):

- вивід (б) і (в) повністю, `CARD` і `STALE`;
- вивід `vn db migrate`, обох звірок прав (г) і `vn site build --full`;
- для `a1` і `b1` — рядки «вітрина: a-…» і «token отримано»;
- вивід кожної команди з «Успіху»;
- кожну команду, яка відмовила, — з текстом помилки (Google чи бази — класом і SQLSTATE).

Пароля, `.env`, адреси бази й значень секретів не повертати.

**На чому стоїть.** Слово власника 2026-12-29 у відповідь на питання сесії «прибрати все пробне з сайту й Майстерні
і заодно підправити той час?», дослівно: «Так, добре, стирай все. Всі старі дані.» (картка 78,
https://trello.com/c/xAwO6zYD). Заодно стирання закриває питання https://trello.com/c/AwNZneAU — 20 вітрин з часом
на 1,4 с раніше за журнал зникають разом з рештою, і `vn log replay` — «збіг» від першого рядка.
