# 009 — відкритий сайт: Firebase Hosting, будівник `vitryny-pub` і розклад щохвилини

**Що зробити.** Увімкнути Firebase Hosting у проєкті `vitryny-dev-481925`, створити сайт, service account і
IAM-користувача бази для будівника сайту, викласти будівник сервісом Cloud Run `vitryny-pub` з того самого образу, що
`vitryny-dev`, і поставити Cloud Scheduler, який будить його щохвилини (картка 65; Docs/architecture.md, «Відкритий
сайт» і «Як складаються сторінки»). Код — коміт картки 65 у гілці `small` (`src/vitryny/jobs/site/`,
`src/vitryny/web/app.py: create_pub_app`, міграція `src/vitryny/store/migrations/0017_site.sql`).

Межі:

- кожна команда — з `--project $P` (у REST — цей проєкт у шляху); `gcloud config` і ADC сервера не міняти;
- файлів ключів service accounts не створювати; `allUsers` нікому не давати (сайт віддає Firebase Hosting сам,
  `vitryny-pub` — `--no-allow-unauthenticated`); прав у схемі `public` бази для `vitryny-pub` не давати;
- `.env`, пароля й значення секрету не друкувати; файлів проєкту (`/home/lao/projects/social-network`, `$KLON`) не
  міняти — лише `/home/lao/vitryny-deploy/deploy.sh` у кроці (е).

```
P=vitryny-dev-481925
R=europe-west3
KLON=/home/lao/vitryny-deploy/social-network
PUBSA=vitryny-pub@$P.iam.gserviceaccount.com
OPS=vitryny-ops@$P.iam.gserviceaccount.com
TOKEN() { gcloud auth print-access-token; }
```

### (а) Firebase у проєкті

```
gcloud services enable firebase.googleapis.com firebasehosting.googleapis.com --project $P
curl -sS -X POST -H "Authorization: Bearer $(TOKEN)" -H "x-goog-user-project: $P" \
  "https://firebase.googleapis.com/v1beta1/projects/$P:addFirebase"
```

Firebase уже є (`ALREADY_EXISTS`) — далі. `addFirebase` повертає Operation: дочекатися `done` (GET
`https://firebase.googleapis.com/v1beta1/НАЗВА_OPERATION`).

### (б) Сайт Hosting

```
for SITE in connectbyinterests connect-by-interests connectbyinterests-site; do
  curl -sS -X POST -H "Authorization: Bearer $(TOKEN)" -H "x-goog-user-project: $P" -H "Content-Type: application/json" \
    "https://firebasehosting.googleapis.com/v1beta1/projects/$P/sites?siteId=$SITE" -d '{}' && break
done
```

Перший незайнятий — це SITE (зайнято — Google відповідає помилкою, тоді наступна назва). Зберегти лише 30 версій
(стартове число):

```
curl -sS -X PATCH -H "Authorization: Bearer $(TOKEN)" -H "x-goog-user-project: $P" -H "Content-Type: application/json" \
  "https://firebasehosting.googleapis.com/v1beta1/sites/$SITE/config?updateMask=maxVersions" -d '{"maxVersions": 30}'
```

### (в) Service account `vitryny-pub` і ролі

```
gcloud iam service-accounts create vitryny-pub --project $P --display-name "vitryny: будівник сайту"
for role in roles/cloudsql.client roles/cloudsql.instanceUser roles/firebasehosting.admin roles/aiplatform.user $VS_READ; do
  gcloud projects add-iam-policy-binding $P --member "serviceAccount:$PUBSA" --role $role --condition None
done
gcloud projects add-iam-policy-binding $P --member "serviceAccount:$OPS" --role roles/firebasehosting.admin --condition None
```

`VS_READ` — роль Agent Retrieval, яка лише читає об'єкти й шукає (для схожих вітрин, картка 66), з переліку, як у
002 (г):

```
gcloud iam roles list --filter "name:roles/vectorsearch." --format "table(name,title)"
VS_READ=roles/vectorsearch.ОБРАНА
```

Оригінали текстів — лише читати й лише об'єкти `text/`:

```
gcloud storage buckets add-iam-policy-binding gs://$P-vitryny-dev-originals --project $P \
  --member "serviceAccount:$PUBSA" --role roles/storage.objectViewer \
  --condition 'expression=resource.name.startsWith("projects/_/buckets/'$P'-vitryny-dev-originals/objects/text/"),title=text-only'
```

### (г) IAM-користувач бази `vitryny-pub`

Схем `pub` і `site` ще немає — спершу міграція з клону (у спільній базі 0017 уже може бути — тоді «нового немає»):

```
cd $KLON && git fetch -q origin small && git log -1 --format=%h origin/small
uv run vn db migrate --at dev
gcloud sql users create vitryny-pub@$P.iam --instance vitryny-dev --type cloud_iam_service_account --project $P
```

Права — від імені `vitryny`, як у 002 (ґ) (адресу не друкувати):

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
```

Звірка — таблиць `public`, які він читає, має бути 0:

```
psql "$DATABASE_URL" -At -c "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
  WHERE n.nspname = 'public' AND c.relkind IN ('r','p','v','m')
  AND has_table_privilege('vitryny-pub@vitryny-dev-481925.iam', c.oid, 'SELECT')"
```

### (ґ) Cloud Run `vitryny-pub` — коли cron виклав коміт 65

Коли `/home/lao/vitryny-deploy/deploy.log` має рядок «КОМІТ викладено: …» з комітом картки 65 чи новішим:

```
REV=$(gcloud run services describe vitryny-dev --region $R --project $P --format 'value(status.latestReadyRevisionName)')
IMAGE=$(gcloud run revisions describe $REV --region $R --project $P --format 'value(status.imageDigest)')
echo "$IMAGE"
```

Змінні — `[env]` з `$KLON/deploy/dev.toml` рядок за рядком (як у 003), поверх — `DB_IAM_USER`, `SITE_ID`, `SITE_URL`;
`SITE_INDEX` не ставити (сайт увесь `noindex` до картки 70); `REP_ROOT` — лише якщо він є на `vitryny-dev` (картка 55):

```
gcloud run deploy vitryny-pub --image "$IMAGE" --region $R --project $P \
  --service-account $PUBSA --no-allow-unauthenticated --ingress internal \
  --max-instances 1 --concurrency 1 --timeout 300 \
  --command /app/.venv/bin/uvicorn \
  --args vitryny.web.app:create_pub_app,--factory,--host,0.0.0.0,--port,8080,--no-access-log \
  --set-env-vars "РЯДКИ_[env]_З_dev.toml,DB_IAM_USER=vitryny-pub@$P.iam,SITE_ID=$SITE,SITE_URL=https://$SITE.web.app"
PUB=$(gcloud run services describe vitryny-pub --region $R --project $P --format 'value(status.url)')
gcloud run services update vitryny-dev --region $R --project $P --update-env-vars SITE_URL=https://$SITE.web.app
```

(`SIGNING_KEY` будівнику не потрібен.) Якщо SITE не `connectbyinterests` — `SITE_ID` і `SITE_URL` у `deploy/dev.toml`
інші: це файл проєкту, його не міняти, а повернути SITE (поправить наступна картка).

### (д) Cloud Scheduler щохвилини

`vitryny-scheduler` (немає — створити) і завдання в $R:

```
gcloud iam service-accounts describe vitryny-scheduler@$P.iam.gserviceaccount.com --project $P \
  || gcloud iam service-accounts create vitryny-scheduler --project $P --display-name "vitryny: Cloud Scheduler"
SCHED=vitryny-scheduler@$P.iam.gserviceaccount.com
gcloud run services add-iam-policy-binding vitryny-pub --region $R --project $P \
  --member "serviceAccount:$SCHED" --role roles/run.invoker
gcloud scheduler jobs create http vitryny-dev-site --location $R --project $P \
  --schedule '* * * * *' --time-zone Etc/UTC --http-method POST --uri "$PUB/jobs/site" \
  --oidc-service-account-email $SCHED --oidc-token-audience "$PUB" --attempt-deadline 300s
```

### (е) deploy.sh

У `/home/lao/vitryny-deploy/deploy.sh` після рядка з перевіркою digest (`[ "$NEW_DIGEST" != "$OLD_DIGEST" ] || …`):

```
gcloud run deploy vitryny-pub --image "$NEW_DIGEST" --region $R --project $P --quiet
```

**Успіх.** З `$KLON` (SITE інший, ніж у `deploy/dev.toml`, — `vn site build` не запускати, повернути SITE):

```
uv run vn site build --full --at dev
```

— «стан: released». Тоді:

```
gcloud scheduler jobs run vitryny-dev-site --location $R --project $P
```

і за хвилину:

```
uv run vn site get /site.css --at dev
uv run vn site get /p/c-100000000000 --at dev --find 'Page not found'
```

— перший 200, другий 404 і «знайдено».

**Повернути** (у `~/sonko/done/` під тією самою назвою):

- SITE, PUB (`status.url` `vitryny-pub`), digest образу (`$IMAGE`);
- обрану роль `VS_READ`;
- вивід звірки (г) і трьох перевірок з «Успіху», останній рядок завдання `vitryny-dev-site` у Cloud Logging
  (стан і числа, рядок JSON);
- рядок, дописаний у `deploy.sh`;
- кожну команду, яка відмовила, — з текстом помилки Google.

Пароля, `.env` і значення секрету не повертати. Гроші — у безплатних межах: Firebase Hosting Spark (10 ГБ сховища,
360 МБ на день), Cloud Run з `--max-instances 1`, три завдання Cloud Scheduler безплатно.

**На чому стоїть.** Слова власника 2026-12-27 (`Docs/answers.md`), дослівно: «сайт з тими вітринами має бути
доступний. Причина в тому основне SEO. Тому що все одно потрібна видимість, потрібно, щоб була нагода, щоб люди нас
знайшли. Відповідно, нам треба, щоб ті дані десь були відкриті і щоб кожна така вітрина була точена під GEO, тобто LLM
Visibility.»; «Добре, а що там черга рухається? Напишеш картки, кидай їх в продакшн, в чергу.» і «Так, поїхали.
Значить, Google Cloud. Сонька тобі дасть ключі. Або там все настроїть, він то вміє.» Сайт і будівник — Docs/architecture.md,
«Відкритий сайт» (картка 64). Передати цей запит Сонькові — питання власникові з картки 65 («доступ»).
