# 014 — відкрити connectbyinterests.com для пошуку: Search Console, sitemap, Bing, IndexNow

**Що зробити.** Відкрити сайт https://connectbyinterests.com для пошуковиків і AI-асистентів (картка 70): корінь
домену на сайті (якщо ще ні), сайт без `noindex`, ключ IndexNow на сайті, домен підтверджено в Google Search Console
з поданим sitemap, запис Bing (лише якщо власник його дав), усі адреси сайту — в IndexNow. Застосунок
`https://app.connectbyinterests.com` лишається поза пошуком (`X-Robots-Tag: noindex` від сервера — його не чіпати).

Що вже в коді (commit картки 70, звірено з кодом):

- `SITE_INDEX = "1"` — перемикач: без нього будівник ставить `noindex` на весь сайт (meta robots і
  `X-Robots-Tag` у `firebase.json`);
- `INDEXNOW_KEY` — ключ IndexNow; будівник кладе `/КЛЮЧ.txt` у корінь сайту і після кожного випуску шле змінені
  адреси в IndexNow. Ключ відкритий: IndexNow сам читає його з сайту;
- обидва рядки — у `[env]` `deploy/dev.toml` і `deploy/prod.toml` (той самий сайт і той самий будівник
  `vitryny-pub`); `deploy/local.toml` їх гасить;
- `vn site build --full --at dev` — повна перебудова сайту зі змінних профілю (без неї будівник на нові змінні
  відповідає `needs_full`);
- `vn site console token|verify|status` — Google Search Console як `vitryny-ops` (ресурс `sc-domain:ДОМЕН`, sitemap
  `https://connectbyinterests.com/sitemap.xml`); `vn site indexnow [--dry]` — адреси з живого sitemap до IndexNow.

Межі:

- кожна `gcloud` — з `--project $P`; `gcloud config` і ADC сервера не міняти;
- змінні сервісів — лише `--update-env-vars` (не `--set-env-vars`): решта змінних, секрети, образ, ingress, IAM і
  service account лишаються;
- DNS — лише додати записи нижче, наявних не чіпати. Записи DNS ставить власник сам (Docs/answers.md, 2026-12-28:
  «За доменні записи я там потурбуюсь.»; домен у Namecheap BasicDNS): поверни йому тип, ім'я й значення і чекай,
  поки `dig` їх покаже;
- файлів ключів service accounts не створювати; адрес пошти, token доступу, `.env` і значень секретів не
  друкувати й не повертати;
- файлів проєкту (`/home/lao/projects/social-network`, `$KLON`) не міняти й не комітити.

```
P=vitryny-dev-481925
R=europe-west3
KLON=/home/lao/vitryny-deploy/social-network
```

Кожна `vn` — `cd $KLON && uv run vn …`.

### (0) Код картки 70 у клоні

```
git -C $KLON log --oneline --grep '^70 '
grep -n '^SITE_INDEX\|^INDEXNOW_KEY\|^SITE_URL\|^BASE_URL' $KLON/deploy/dev.toml $KLON/deploy/prod.toml
```

Порожньо — чекати: cron (`deploy.sh`) підтягує гілку `small`. Запит 013 (адреси домену в змінних `vitryny-dev` і
`vitryny-pub`) має бути виконано; ні — спершу його (а) і (б).

### (а0) Корінь домену на сайті — лише якщо ще ні

```
cd $KLON && uv run vn site get / --at prod
```

Код 200 — крок пропустити. Інакше (SITE — `SITE_ID` з `deploy/prod.toml`, `connectbyinterests`):

```
TOKEN=$(gcloud auth print-access-token --impersonate-service-account vitryny-ops@$P.iam.gserviceaccount.com)
curl -s -X POST -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{}' \
  "https://firebasehosting.googleapis.com/v1beta1/projects/$P/sites/connectbyinterests/customDomains?customDomainId=connectbyinterests.com"
curl -s -H "Authorization: Bearer $TOKEN" \
  "https://firebasehosting.googleapis.com/v1beta1/projects/$P/sites/connectbyinterests/customDomains/connectbyinterests.com"
```

З відповіді GET власникові — лише записи з `requiredDnsUpdates.desired`, де `requiredAction` `ADD` (і
`cert.verification.dns`, якщо є); `REMOVE` не виконувати — повернути. Дочекатися `hostState` `HOST_ACTIVE` і
`cert.state` `CERT_ACTIVE` (буває годинами); тоді `uv run vn site get / --at prod` — 200.

### (а) API

```
gcloud services enable siteverification.googleapis.com searchconsole.googleapis.com --project $P
```

### (б) Змінні будівника і весь сайт заново

Значення — дослівно з `[env]` `$KLON/deploy/prod.toml` (рядки `SITE_INDEX` і `INDEXNOW_KEY`):

```
KEY=$(sed -n 's/^INDEXNOW_KEY = "\([a-zA-Z0-9-]*\)".*/\1/p' $KLON/deploy/prod.toml)
gcloud run services update vitryny-pub --region $R --project $P \
  --update-env-vars SITE_INDEX=1,INDEXNOW_KEY=$KEY,SITE_URL=https://connectbyinterests.com,BASE_URL=https://app.connectbyinterests.com
gcloud run services update vitryny-dev --region $R --project $P \
  --update-env-vars SITE_URL=https://connectbyinterests.com
cd $KLON && uv run vn site build --full --at dev
uv run vn site get / --at prod
uv run vn site get / --at prod --find noindex
```

`SITE_URL` і `BASE_URL` — ті самі, що ставить 013 (повтор безпечний). Будівник — «стан: released», рядок
`indexnow:` — 200 чи 202 (повна перебудова шле всі сторінки). `vn site get /` — заголовка `X-Robots-Tag` немає,
з `--find noindex` — «немає».

### (в) Запис TXT для Google

```
uv run vn site console token --at prod
```

Власникові: запис TXT на корені домену (`@`), значення — рядок `значення:` з виводу; наявних записів TXT не
чіпати, новий — поруч. Чекати, доки видно:

```
dig TXT connectbyinterests.com +short
```

### (г) Підтвердити домен, ресурс і sitemap

```
uv run vn site console verify --at prod
```

— «підтверджено», ресурс `sc-domain:connectbyinterests.com` і sitemap — 200 чи 204. «не підтверджено» —
повторити за кілька хвилин (DNS розходиться не відразу).

### (ґ) Bing — лише якщо в запиті є рядок Bing від власника

Запис CNAME дослівно з рядка власника (`….connectbyinterests.com` → `verify.bing.com`); ставить власник. Тоді:

```
dig CNAME ІМ'Я +short
```

— `verify.bing.com.` Verify у Bing Webmaster Tools тисне власник.

### (д) IndexNow

Рядок `indexnow:` у виводі будівника з (б) — 200 чи 202. Ні — ще раз:

```
uv run vn site indexnow --at prod
```

— 200 чи 202.

**Успіх.** З `$KLON`:

```
uv run vn site console status --at prod                                                        # sc-domain:connectbyinterests.com, sitemap подано, errors 0
uv run vn site get /join --at prod --find 'https://app.connectbyinterests.com/mcp'              # «знайдено»
uv run vn site get /robots.txt --at prod --find 'Sitemap: https://connectbyinterests.com/sitemap.xml'  # «знайдено»
uv run vn site get /sitemap.xml --at prod --find 'https://connectbyinterests.com/join'           # «знайдено»
uv run vn site indexnow --dry --at prod                                                         # «ключ на сайті … є»
uv run vn call GET /authorize --at prod                                                         # X-Robots-Tag: noindex
curl -s https://connectbyinterests.web.app/join | grep -c 'rel="canonical" href="https://connectbyinterests.com/join"'  # 1
```

Останній рядок — копія сайту на web.app: ті самі файли, canonical веде на домен.

**Повернути** (у `~/sonko/done/` під тією самою назвою): вивід кожної `vn` (з (б) — увесь вивід будівника),
записи DNS, передані власникові (тип, ім'я, значення), і чи їх видно в `dig`; кожну команду, що відмовила, — з
текстом помилки Google. Token доступу й адрес пошти не повертати.

**На чому стоїть.** Слова власника (`Docs/answers.md`), дослівно: 2026-12-27 — «сайт з тими вітринами має бути
доступний. Причина в тому основне SEO. Тому що все одно потрібна видимість, потрібно, щоб була нагода, щоб люди нас
знайшли. Відповідно, нам треба, щоб ті дані десь були відкриті і щоб кожна така вітрина була точена під GEO, тобто LLM
Visibility.»; «Добре, домен я потім куплю. Значить, бери Connect by Interests.»; «А чому не можна відкрити для пошуку
без відповіді? Що це за фігня? Я веду той сайт. Ну, типу, це не комерційний сайт.» Search Console, Bing, sitemap і
IndexNow — у «Відкритому сайті» Docs/architecture.md (картка 64): це розгортання затвердженого. Відповідь власника на
питання картки 70 (з рядком Bing, якщо він його дав) — дослівно з датою; її вписує сесія з власником.
