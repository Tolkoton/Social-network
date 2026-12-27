# 002 — ресурси Google Cloud для dev-проєкту vitryny-dev-481925

**Що зробити.** Доставити в уже наявний проєкт `vitryny-dev-481925` усе, що назвав профіль
`/home/lao/projects/social-network/deploy/dev.toml`. Усі команди — з теки `/home/lao/projects/social-network`.

Межі:

- проєкт `vitryny-dev-481925` уже є й прив'язаний до рахунку власника (Сонько, 2026-12-27) — нового не створювати;
  кожна команда — з `--project vitryny-dev-481925` (у REST — цей проєкт у шляху);
- `gcloud config` і ADC сервера не міняти (`gcloud config set`, `gcloud auth application-default login` — ні):
  ними живуть інші проєкти;
- чужого проєкту не торкатися: принципал ADC цього сервера живе в `pocket-lawyer-431614`, але все нижче міняє лише
  `vitryny-dev-481925`; якщо Google попросить щось увімкнути в іншому проєкті — не вмикати, повернути текст помилки;
- файлів ключів service accounts не створювати; паролів, `.env` і значення секрету не друкувати.

Нижче `P=vitryny-dev-481925`, `R=europe-west3`:

```
P=vitryny-dev-481925
R=europe-west3
TOKEN() { gcloud auth print-access-token; }
```

### (б) API

```
gcloud services enable --project $P \
  run.googleapis.com sqladmin.googleapis.com modelarmor.googleapis.com storage.googleapis.com \
  aiplatform.googleapis.com vectorsearch.googleapis.com cloudscheduler.googleapis.com \
  secretmanager.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com \
  logging.googleapis.com iamcredentials.googleapis.com
```

### (в) Service accounts і Token Creator

```
gcloud iam service-accounts create vitryny-run --project $P --display-name "vitryny: сервер Cloud Run"
gcloud iam service-accounts create vitryny-ops --project $P --display-name "vitryny: оператор vn"
RUN=vitryny-run@$P.iam.gserviceaccount.com
OPS=vitryny-ops@$P.iam.gserviceaccount.com
```

Принципал нинішнього ADC сервера. Файлу `~/.config/gcloud/application_default_credentials.json` на сервері немає, тож ADC —
metadata server; 2026-12-27 це був `sonny-subscriber@pocket-lawyer-431614.iam.gserviceaccount.com`. Перевірити:

```
ADC=$(curl -s -H Metadata-Flavor:Google \
  http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/email)
echo "$ADC"
gcloud iam service-accounts add-iam-policy-binding $OPS --project $P \
  --member "serviceAccount:$ADC" --role roles/iam.serviceAccountTokenCreator
```

(Якщо файл ADC з'явився — принципал з нього, `client_email` чи обліковий запис користувача; `--member` тоді відповідний.)

### (д) Бакети

```
cat > /tmp/vitryny-quarantine-lifecycle.json <<'EOF'
{"rule": [{"action": {"type": "Delete"}, "condition": {"age": 1}}]}
EOF
gcloud storage buckets create gs://$P-vitryny-dev-quarantine --project $P --location $R \
  --uniform-bucket-level-access --public-access-prevention \
  --lifecycle-file /tmp/vitryny-quarantine-lifecycle.json
gcloud storage buckets create gs://$P-vitryny-dev-originals --project $P --location $R \
  --uniform-bucket-level-access --public-access-prevention
```

### (ж) Секрет

32 випадкові байти base64url (без `=`), значення не друкувати:

```
python3 -c 'import secrets, sys; sys.stdout.write(secrets.token_urlsafe(32))' | \
  gcloud secrets create vitryny-dev-signing-key --project $P \
    --replication-policy user-managed --locations $R --data-file -
```

### (г) Ролі

Назву ролі користувача Agent Retrieval (читати й писати об'єкти колекцій і шукати, не admin) — з переліку:

```
gcloud iam roles list --filter "name:roles/vectorsearch." --format "table(name,title)"
VS_ROLE=roles/vectorsearch.ОБРАНА
```

vitryny-ops:

```
for role in roles/cloudsql.client roles/modelarmor.user roles/aiplatform.user $VS_ROLE roles/logging.viewer; do
  gcloud projects add-iam-policy-binding $P --member "serviceAccount:$OPS" --role $role --condition None
done
```

vitryny-run — ті самі, крім Logs Viewer, і ще Cloud SQL Instance User:

```
for role in roles/cloudsql.client roles/cloudsql.instanceUser roles/modelarmor.user roles/aiplatform.user $VS_ROLE; do
  gcloud projects add-iam-policy-binding $P --member "serviceAccount:$RUN" --role $role --condition None
done
```

Обом — Storage Object Admin на двох бакетах і Secret Accessor на секреті:

```
for sa in $OPS $RUN; do
  for b in $P-vitryny-dev-quarantine $P-vitryny-dev-originals; do
    gcloud storage buckets add-iam-policy-binding gs://$b --project $P --member "serviceAccount:$sa" --role roles/storage.objectAdmin
  done
  gcloud secrets add-iam-policy-binding vitryny-dev-signing-key --project $P \
    --member "serviceAccount:$sa" --role roles/secretmanager.secretAccessor
done
```

### (ґ) Cloud SQL: IAM-користувач vitryny-run

Екземпляр `vitryny-dev` (PostgreSQL 16, `cloudsql.iam_authentication=on`) і база `vitryny` уже є; власник бази й таблиць —
користувач `vitryny` з `.env` (Сонько, 2026-12-27). Не створювати й не міняти їх. Додати IAM-користувача:

```
gcloud sql users create vitryny-run@$P.iam --instance vitryny-dev --type cloud_iam_service_account --project $P
```

Права — від імені `vitryny`, з адресою з `.env` (екземпляр пускає лише з цього сервера; адресу не друкувати):

```
set -a; . /home/lao/projects/social-network/.env; set +a
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 <<'EOF'
GRANT USAGE ON SCHEMA public TO "vitryny-run@vitryny-dev-481925.iam";
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "vitryny-run@vitryny-dev-481925.iam";
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO "vitryny-run@vitryny-dev-481925.iam";
ALTER DEFAULT PRIVILEGES FOR ROLE vitryny IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO "vitryny-run@vitryny-dev-481925.iam";
ALTER DEFAULT PRIVILEGES FOR ROLE vitryny IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO "vitryny-run@vitryny-dev-481925.iam";
EOF
```

(`GRANT … ON ALL …` — бо таблиці вже можуть бути; `ALTER DEFAULT PRIVILEGES` — для тих, що створить `vitryny` потім.)

### (е) Шаблони Model Armor

Шаблон `vitryny-dev` у `europe-west3` і такий самий у `eu` (лише там Model Armor перевіряє малюнки): prompt injection і
jailbreak (найсуворіший поріг `LOW_AND_ABOVE`), malicious URIs, multi-language detection. У gcloud прапорця
multi-language detection немає, тому REST:

```
cat > /tmp/vitryny-armor.json <<'EOF'
{
  "filterConfig": {
    "piAndJailbreakFilterSettings": {"filterEnforcement": "ENABLED", "confidenceLevel": "LOW_AND_ABOVE"},
    "maliciousUriFilterSettings": {"filterEnforcement": "ENABLED"}
  },
  "templateMetadata": {"multiLanguageDetection": {"enableMultiLanguageDetection": true}}
}
EOF
for L in europe-west3 eu; do
  curl -sS -X POST -H "Authorization: Bearer $(TOKEN)" -H "Content-Type: application/json" \
    "https://modelarmor.$L.rep.googleapis.com/v1/projects/$P/locations/$L/templates?templateId=vitryny-dev" \
    -d @/tmp/vitryny-armor.json
done
```

### (є) Модель Gemini Embedding 2 і шість колекцій Agent Retrieval

Спершу назва моделі Gemini Embedding 2, доступної в `europe-west3` (сторінка моделей Vertex AI), і розмір її вектора —
тим самим шляхом, яким піде код (`google-genai`, Vertex AI, `europe-west3`):

```
MODEL=НАЗВА_МОДЕЛІ
uv run python - "$MODEL" <<'EOF'
import subprocess, sys
from google import genai
from google.oauth2.credentials import Credentials
token = subprocess.check_output(["gcloud", "auth", "print-access-token"], text=True).strip()
client = genai.Client(vertexai=True, project="vitryny-dev-481925", location="europe-west3", credentials=Credentials(token))
print(len(client.models.embed_content(model=sys.argv[1], contents="вітрина").embeddings[0].values))
EOF
DIM=ЧИСЛО_З_ВИВОДУ
```

Тоді шість колекцій у `europe-west3` з полями номер, вид, коди, мови, країна, стан і вектором розміру `DIM`
(слів людини в колекції немає):

```
SCHEMA='{"type":"object","properties":{"number":{"type":"string"},"kind":{"type":"string"},"codes":{"type":"array","items":{"type":"string"}},"languages":{"type":"array","items":{"type":"string"}},"country":{"type":"string"},"state":{"type":"string"}}}'
for kind in workshop skill need interest dating custom; do
  gcloud vector-search collections create vitryny-dev-$kind --location $R --project $P \
    --data-schema "$SCHEMA" --vector-schema "{\"embedding\":{\"denseVector\":{\"dimensions\":$DIM}}}"
done
```

**Успіх.** З `/home/lao/projects/social-network`:

```
uv run vn about --ready --at dev
```

друкує `облікові дані: vitryny-ops@vitryny-dev-481925.iam.gserviceaccount.com` і «є» в кожному рядку — Cloud SQL, два
бакети, шаблон у `europe-west3` і в `eu`, шість колекцій, секрет — крім рядка моделі
(`модель без назви: немає: EMBEDDING_MODEL порожній`: назву й розмір запише в `deploy/dev.toml` картка 04). Через цей
рядок код виходу 1 — очікувано.

**Повернути** (у `~/sonko/done/` під тією самою назвою):

- назву й номер проєкту;
- рядок з'єднання Cloud SQL (`ПРОЄКТ:РЕГІОН:ЕКЗЕМПЛЯР`);
- назву моделі Gemini Embedding 2 і розмір вектора;
- обрану роль Agent Retrieval (`VS_ROLE`) і принципал ADC, якому дано Token Creator;
- вивід `uv run vn about --ready --at dev`; кожну команду, яка відмовила, — з текстом помилки Google.

Пароля, `.env` і значення секрету не повертати.

**На чому стоїть.** Слово власника 2026-12-27 (`Docs/answers.md`, «Що відповів власник»), дослівно:
«Так, поїхали. Значить, Google Cloud. Сонька тобі дасть ключі. Або там все настроїть, він то вміє.» Того ж дня сесія з
власником назвала ціну (Cloud SQL близько 9,37 долара на місяць, решта — близько 0,2 долара до сотні agents) і що пробна
копія буде відкрита в інтернет, бо agents приходять звідти, а пускає їх вхід через OAuth. Це розгортання затвердженого.
