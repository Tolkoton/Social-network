# 005 — нічна робота: Cloud Scheduler будить `vitryny-dev` щоночі

**Що зробити.** Поставити Cloud Scheduler, який щоночі о 03:00 (Europe/Berlin) кличе `POST /jobs/night` сервісу
`vitryny-dev` з OIDC token service account `vitryny-scheduler`, і дати сервісу змінну `SCHEDULER_SA` — чий token
приймати (картка 47; Docs/architecture.md, «Частини системи» — Нічна робота, «Схема» — Cloud Scheduler). Нічна робота
знімає картки, чий строк минув (`src/vitryny/jobs/night.py`); ендпойнт сам перевіряє token
(`src/vitryny/web/routes.py: night_job`), бо сервіс відкритий. Код — коміт картки 47 у гілці `small`: спершу він має
бути викладений (`/home/lao/vitryny-deploy/deploy.log` має рядок з комітом 47 «викладено»).

Межі:

- кожна команда — з `--project $P`; `gcloud config` і ADC сервера не міняти;
- файлів ключів service accounts не створювати; нових ролей нікому не давати (`vitryny-dev` і так відкритий, а
  `vitryny-scheduler` з картки 65 уже має все, щоб Cloud Scheduler брав його OIDC token);
- `.env`, пароля й значення секрету не друкувати; файлів проєкту (`/home/lao/projects/social-network`,
  `/home/lao/vitryny-deploy/social-network`) не міняти;
- змінні сервісу — лише `--update-env-vars` (не `--set-env-vars`: той стирає решту).

ПРОЄКТ і DEV — з `deploy/dev.toml` (`GCP_PROJECT` і хост `BASE_URL`):

```
P=vitryny-dev-481925
R=europe-west3
DEV=vitryny-dev-gsusfflfya-ey.a.run.app
SCHED=vitryny-scheduler@$P.iam.gserviceaccount.com
```

### (а) Service account

Його створив запит 009 (картка 65); немає — створити:

```
gcloud iam service-accounts describe $SCHED --project $P \
  || gcloud iam service-accounts create vitryny-scheduler --project $P --display-name "vitryny: Cloud Scheduler"
```

### (б) `SCHEDULER_SA` у змінні сервісу

```
gcloud run services update vitryny-dev --region $R --project $P --update-env-vars SCHEDULER_SA=$SCHED
```

### (в) Завдання Cloud Scheduler

```
gcloud scheduler jobs create http vitryny-dev-night --project $P --location $R \
  --schedule "0 3 * * *" --time-zone Europe/Berlin --http-method POST --uri https://$DEV/jobs/night \
  --oidc-service-account-email $SCHED --oidc-token-audience https://$DEV/jobs/night
```

Завдання вже є — не видаляти й не перестворювати: `gcloud scheduler jobs describe vitryny-dev-night --project $P
--location $R` і повернути його `schedule`, `httpTarget.uri` і `oidcToken`.

**Успіх.**

```
gcloud scheduler jobs run vitryny-dev-night --project $P --location $R
```

і за хвилину, з `/home/lao/vitryny-deploy/social-network`:

```
uv run vn log tail 3 --at dev
```

— серед рядків є `night.ran`. Немає — `gcloud scheduler jobs describe vitryny-dev-night --project $P --location $R`
(поле `status`) і останні рядки сервісу `vitryny-dev` у Cloud Logging з `night:` чи кодом 401 — повернути їх.

**Повернути** (у `~/sonko/done/` під тією самою назвою): назву завдання (`vitryny-dev-night`) і service account
(`$SCHED`), вивід `jobs run` і `vn log tail 3 --at dev`, і кожну відмову з текстом Google.

**На чому стоїть.** Розгортання вже затвердженого: Cloud Scheduler є в архітектурі (Docs/architecture.md, «Схема»),
проєкт — слово власника в Docs/answers.md (картка 02); нового слова не треба. Гроші — у безплатних межах Cloud
Scheduler (три завдання безплатно; це друге після `vitryny-dev-site`).
