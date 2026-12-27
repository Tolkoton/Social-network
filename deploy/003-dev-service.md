# 003 — dev-сервіс vitryny-dev у Cloud Run і викладка після кожного push гілки `small`

**Що зробити.** Викласти сервер vitryny сервісом Cloud Run `vitryny-dev` у проєкті `vitryny-dev-481925`, регіон
`europe-west3`, з образу за `/home/lao/projects/social-network/Dockerfile` (збирає Cloud Build з `--source`), і
поставити розклад, який викладає кожну нову версію гілки `small` — лише після зеленого `vn canary`.

Межі:

- викладати лише з чистого клону гілки `small`, не з робочого дерева `/home/lao/projects/social-network`
  (там чужі незакомічені файли сесій);
- `gcloud config` і ADC сервера не міняти; кожна команда — з `--project vitryny-dev-481925`;
- `DATABASE_URL` з `.env` у Cloud Run не йде: сервіс ходить у ту саму єдину базу `vitryny` через IAM
  (Cloud SQL Python Connector, користувач `vitryny-run@vitryny-dev-481925.iam`, `src/vitryny/store/db.py: connect()`);
- `.env`, пароля й значення секрету не друкувати; файлів ключів service accounts не створювати.

```
P=vitryny-dev-481925
R=europe-west3
RUN=vitryny-run@$P.iam.gserviceaccount.com
SRC=/home/lao/projects/social-network
KLON=/home/lao/vitryny-deploy/social-network
```

### (а) Чистий клон гілки `small`

```
mkdir -p /home/lao/vitryny-deploy
git clone --branch small --single-branch git@github.com:Tolkoton/Social-network.git $KLON
ln -s $SRC/.env $KLON/.env
mkdir -p $KLON/.cache && cp -a $SRC/.cache/vn $KLON/.cache/vn
```

`.env` — посилання на адресу єдиної бази (для `vn db migrate` і `vn canary` з клону), `.cache/vn/` — копія (ключ підпису
local `signing.key`, права 600). Перед кожною викладкою:

```
git -C $KLON check-ignore .env .cache
```

має надрукувати обидва — `.env` і `.cache`. Інакше не викладати: `gcloud run deploy --source` без `.gcloudignore`
пропускає в Cloud Build те, що в `.gitignore`, і лише тому `.env` і ключі не йдуть у хмару.

### (б) Перша викладка

Спершу замок 5 і міграції з клону:

```
cd $KLON && uv sync --frozen
uv run vn canary            # червоний (код не 0) — не викладати, повернути вивід
uv run vn db migrate --at dev
```

Тоді викладка. Змінні — `[env]` з `$KLON/deploy/dev.toml` дослівно, з `BASE_URL`; секрет — з Secret Manager:

```
gcloud run deploy vitryny-dev --source $KLON --region $R --project $P \
  --service-account $RUN --allow-unauthenticated --min-instances 0 \
  --set-env-vars "GCP_PROJECT=vitryny-dev-481925,REGION=europe-west3,ARMOR_IMAGE_LOCATION=eu,BASE_URL=https://vitryny-dev-695209500099.europe-west3.run.app,CLOUDSQL_INSTANCE=vitryny-dev-481925:europe-west3:vitryny-dev,DB_NAME=vitryny,DB_IAM_USER=vitryny-run@vitryny-dev-481925.iam,QUARANTINE_BUCKET=vitryny-dev-481925-vitryny-dev-quarantine,ORIGINALS_BUCKET=vitryny-dev-481925-vitryny-dev-originals,ARMOR_TEMPLATE=vitryny-dev,COLLECTION_PREFIX=vitryny-dev,EMBEDDING_MODEL=gemini-embedding-001,EMBEDDING_DIM=3072" \
  --set-secrets SIGNING_KEY=vitryny-dev-signing-key:latest
```

Якщо `[env]` у `deploy/dev.toml` на момент викладки інший, ніж тут, — брати з файла, рядок за рядком (`IMPERSONATE_SA`
і `DATABASE_URL` туди не йдуть: їх там і немає).

`--allow-unauthenticated` — бо agents приходять з інтернету; пускає їх вхід через OAuth самого сервера.

Звірка адреси:

```
URL=$(gcloud run services describe vitryny-dev --region $R --project $P --format 'value(status.url)')
echo "$URL"
```

Має бути `https://vitryny-dev-695209500099.europe-west3.run.app`. Розбіжність — поставити справжню і повернути її:

```
gcloud run services update vitryny-dev --region $R --project $P --update-env-vars BASE_URL=$URL
```

Пізніші зміни змінних — лише `--update-env-vars` (не `--set-env-vars`: той стирає решту).

### (в) Розклад: після кожного push гілки `small`

Cron цього сервера (кожні 10 хвилин), один прогін за раз (`flock`), лог — у `/home/lao/vitryny-deploy/deploy.log`.
Скрипт `/home/lao/vitryny-deploy/deploy.sh`:

```
#!/bin/bash
set -euo pipefail
P=vitryny-dev-481925; R=europe-west3; KLON=/home/lao/vitryny-deploy/social-network
cd $KLON
git fetch -q origin small
[ "$(git rev-parse HEAD)" = "$(git rev-parse origin/small)" ] && exit 0
git reset -q --hard origin/small
[ "$(git check-ignore .env .cache | sort | tr '\n' ' ')" = ".cache .env " ] || { echo "check-ignore: не обидва — не викладаю"; exit 1; }
uv sync --frozen
uv run vn canary || { echo "canary червоний — не викладаю (замок 5)"; exit 1; }
uv run vn db migrate --at dev
OLD_DIGEST=$(gcloud run revisions describe "$(gcloud run services describe vitryny-dev --region $R --project $P --format 'value(status.latestReadyRevisionName)')" --region $R --project $P --format 'value(status.imageDigest)')
gcloud run deploy vitryny-dev --source $KLON --region $R --project $P --quiet
NEW_DIGEST=$(gcloud run revisions describe "$(gcloud run services describe vitryny-dev --region $R --project $P --format 'value(status.latestReadyRevisionName)')" --region $R --project $P --format 'value(status.imageDigest)')
[ "$NEW_DIGEST" != "$OLD_DIGEST" ] || { echo "digest образу не змінився: $NEW_DIGEST"; exit 1; }
echo "$(git rev-parse --short HEAD) викладено: $NEW_DIGEST"
```

(`git reset --hard` — лише в клоні `$KLON`, де своїх змін немає; не в `$SRC`.) Повторна викладка не передає
`--set-env-vars` і `--set-secrets`: змінні й секрет лишаються з першої. Рядок cron:

```
*/10 * * * * flock -n /home/lao/vitryny-deploy/deploy.lock /home/lao/vitryny-deploy/deploy.sh >> /home/lao/vitryny-deploy/deploy.log 2>&1
```

Червоний canary, `check-ignore` не про обидва чи digest без змін — версія не викладена; рядок у лозі пояснює чому.

**Успіх.** З `/home/lao/projects/social-network`:

```
uv run vn call GET /.well-known/oauth-protected-resource --at dev
```

— код 200, а `resource` = адреса сервісу + `/mcp` (`https://vitryny-dev-695209500099.europe-west3.run.app/mcp` чи
справжня з `status.url`).

**Повернути** (у `~/sonko/done/` під тією самою назвою):

- адресу сервісу (`status.url`) і чи збіглася з `BASE_URL`;
- digest образу (`status.imageDigest` ревізії);
- вивід `vn canary`, `vn db migrate --at dev` і `vn call GET /.well-known/oauth-protected-resource --at dev`;
- що розклад стоїть (рядок `crontab -l`) і перший рядок `deploy.log`;
- кожну команду, яка відмовила, — з текстом помилки Google.

Пароля, `.env` і значення секрету не повертати.

**На чому стоїть.** Слово власника 2026-12-27 (`Docs/answers.md`, «Що відповів власник»), дослівно:
«Так, поїхали. Значить, Google Cloud. Сонька тобі дасть ключі. Або там все настроїть, він то вміє.» Того ж дня сесія з
власником назвала ціну (Cloud SQL близько 9,37 долара на місяць, решта — близько 0,2 долара до сотні agents) і що пробна
копія буде відкрита в інтернет, бо agents приходять звідти, а пускає їх вхід через OAuth. Проєкт `vitryny-dev-481925`
(номер 695209500099) — відповідь Сонька на 002 там само. Це розгортання затвердженого.
