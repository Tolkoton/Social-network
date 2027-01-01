# 004 — постійний домен connectbyinterests.com: два сайти Firebase Hosting перед тим самим сервісом

**Що зробити.** Поставити домен `connectbyinterests.com` перед нинішнім сервісом `vitryny-dev` через Firebase
Hosting (картка 22; `Docs/domain.md`). На одному домені — дві адреси:

- `connectbyinterests.com` — відкритий сайт, той самий сайт Firebase Hosting `connectbyinterests` з запиту 009
  (`SITE_ID` у `deploy/dev.toml`), готові файли без rewrites;
- `app.connectbyinterests.com` — MCP, вхід і сторінки під passkey: новий сайт Firebase Hosting (стартова назва
  `connectbyinterests-app`) з rewrite `**` на сервіс `vitryny-dev` у europe-west3 (`deploy/firebase/firebase.json`).

Записів DNS у реєстратора (Namecheap) Сонько не додає й доступу до нього не просить: їх додає власник сам за
`Docs/dns.md`. Сонько повертає, які записи показав Firebase.

Межі:

- кожна команда — з `--project $P` (у REST — цей проєкт у шляху); `gcloud config` і ADC сервера не міняти;
- файлів ключів service accounts не створювати; `allUsers` нікому не давати (сервіс `vitryny-dev` уже приймає запити
  з інтернету, як і раніше);
- `.env` і значень секретів не друкувати; файлів проєкту (`/home/lao/projects/social-network`, `$KLON`) не міняти й
  не комітити: `BASE_URL` і `RP_ID` у `deploy/dev.toml` міняє окрема картка після твоєї відповіді;
- записів `REMOVE` з відповіді Firebase не виконувати (це DNS власника) — лише повернути.

```
P=vitryny-dev-481925
R=europe-west3
KLON=/home/lao/vitryny-deploy/social-network
SITE=connectbyinterests          # сайт 65 (запит 009), SITE_ID у deploy/dev.toml
DOMAIN=connectbyinterests.com
APP=app.connectbyinterests.com
TOKEN() { gcloud auth print-access-token; }
FIREBASE() { npx -y firebase-tools@latest "$@"; }
```

`firebase-tools` — як тобі зручно увійти (твій обліковий запис чи ADC); ключів service account для нього не робити.

### (0) Чекати, доки сервіс стоїть на коді картки 22

```
git -C $KLON log --oneline --grep '^22 '
grep ' викладено: ' /home/lao/vitryny-deploy/deploy.log | tail -1
```

Перший вивід не порожній, а останній рядок «… викладено» — з комітом картки 22 чи новішим (`git -C $KLON log --oneline`
показує, котрий новіший). Ні — чекати cron (він іде кожні 10 хвилин). Так треба: код 22 ставить cookie сесії
`__session` (інших cookie Firebase до сервісу не пропускає) і читає `RP_ID`.

### (а) Firebase у проєкті

За відповіддю на 009 Firebase уже є. Перевірити:

```
curl -sS -H "Authorization: Bearer $(TOKEN)" -H "x-goog-user-project: $P" \
  "https://firebase.googleapis.com/v1beta1/projects/$P"
```

Відповідь з `projectId` — далі. 404 — спершу як (а) запиту 009:

```
gcloud services enable firebase.googleapis.com firebasehosting.googleapis.com --project $P
curl -sS -X POST -H "Authorization: Bearer $(TOKEN)" -H "x-goog-user-project: $P" \
  "https://firebase.googleapis.com/v1beta1/projects/$P:addFirebase"
```

і дочекатися `done` Operation.

### (б) Сайт застосунку

```
for SITE_APP in connectbyinterests-app cbi-app connectbyinterests-mcp; do
  FIREBASE hosting:sites:create $SITE_APP --project $P && break
done
```

Перший незайнятий — це SITE_APP (зайнято — Firebase відповідає помилкою, тоді наступна назва).

### (в) Rewrite на сервіс

SITE_APP — `connectbyinterests-app`:

```
cd $KLON/deploy/firebase && FIREBASE deploy --only hosting --project $P
```

Інша назва — з копії теки поза клоном (файлів клону не міняти):

```
T=$(mktemp -d) && cp -r $KLON/deploy/firebase/. $T/ \
  && sed -i "s/\"connectbyinterests-app\"/\"$SITE_APP\"/" $T/firebase.json \
  && cd $T && FIREBASE deploy --only hosting --project $P
```

Перевірка rewrite (сервіс відповідає через Firebase):

```
curl -sS -D - -o /dev/null https://$SITE_APP.web.app/robots.txt
```

— код 200 і заголовок `x-robots-tag: noindex`.

### (г) Власні домени

```
for PAIR in "$SITE_APP $APP" "$SITE $DOMAIN"; do
  set -- $PAIR
  curl -sS -X POST -H "Authorization: Bearer $(TOKEN)" -H "x-goog-user-project: $P" -H "Content-Type: application/json" \
    "https://firebasehosting.googleapis.com/v1beta1/projects/$P/sites/$1/customDomains?customDomainId=$2" -d '{}'
done
```

Кожен повертає Operation. Домен уже є (`ALREADY_EXISTS`) — далі. Тоді стан обох:

```
curl -sS -H "Authorization: Bearer $(TOKEN)" -H "x-goog-user-project: $P" \
  "https://firebasehosting.googleapis.com/v1beta1/projects/$P/sites/$SITE_APP/customDomains/$APP"
curl -sS -H "Authorization: Bearer $(TOKEN)" -H "x-goog-user-project: $P" \
  "https://firebasehosting.googleapis.com/v1beta1/projects/$P/sites/$SITE/customDomains/$DOMAIN"
```

Повернути з кожного: `requiredDnsUpdates.desired` (кожен запис: `domainName`, `type`, `rdata`, `requiredAction`),
`requiredDnsUpdates.discovered`, `hostState`, `ownershipState`, `cert.state`. Записи з `requiredAction` `ADD` власник
додасть у Namecheap; `REMOVE` — теж повернути, не виконувати.

Тут перша частина закінчується: поверни відповідь. Друга — коли власник додасть записи.

### (ґ) Друга частина — коли домени ожили

Коли власник скаже, що записи додано, і в обох GET з (г) `hostState` — `HOST_ACTIVE`, `ownershipState` —
`OWNERSHIP_ACTIVE`, а `cert.state` — `CERT_ACTIVE` (Firebase ставить сертифікат сам, це може тривати до доби):

```
gcloud run services update vitryny-dev --region $R --project $P \
  --update-env-vars BASE_URL=https://$APP,RP_ID=$DOMAIN
gcloud scheduler jobs update http vitryny-dev-night --project $P --location $R \
  --oidc-service-account-email vitryny-scheduler@$P.iam.gserviceaccount.com \
  --oidc-token-audience https://$APP/jobs/night
```

Завдання нічної роботи (запит 005) і далі йде прямо на адресу `run.app` (`--uri` не міняти), але сервер приймає
token лише для `BASE_URL` + `/jobs/night`, тож `audience` — нова адреса. Якщо запит 011 (підключені акаунти) уже
виконано — повернути це: адреси повернення там стоять на `run.app`, і їх треба буде додати для `https://$APP`.

**Успіх.** З `$KLON`:

```
uv run vn about --at prod
uv run vn smoke --at prod
uv run vn call GET /robots.txt --at prod
uv run vn site get / --at prod
gcloud scheduler jobs run vitryny-dev-night --project $P --location $R
```

— `vn about` показує `BASE_URL` `https://app.connectbyinterests.com` і RP ID `connectbyinterests.com`; `vn smoke`
зелений (усі кроки «збіг»); `/robots.txt` — 200 і `X-Robots-Tag: noindex`; `/` сайту — 200; останній запуск
`vitryny-dev-night` (`gcloud scheduler jobs describe vitryny-dev-night --project $P --location $R`, поле `status`) —
без помилки.

**Повернути** (у `~/sonko/done/` під тією самою назвою):

- SITE_APP і вивід перевірки rewrite з (в);
- з обох GET у (г): записи `desired` і `discovered` (тип, ім'я, значення, `requiredAction`), `hostState`,
  `ownershipState`, `cert.state`;
- після другої частини — вивід п'яти команд «Успіху» і `status` завдання `vitryny-dev-night`; чи виконано 011;
- кожну команду, яка відмовила, — з текстом помилки Google чи Firebase.

Гроші — у безплатних межах Firebase Hosting (10 ГБ сховища, 360 МБ на день; далі $0.15 за ГБ); домен власник уже
купив сам.

**На чому стоїть.** Слова власника (`Docs/answers.md`), дослівно: 2026-12-27 — «Добре, домен я потім куплю.
Значить, бери Connect by Interests.»; 2026-12-28 — «За доменні записи я там потурбуюсь.»; 2027-01-01 (розпізнавання
голосу; сказано «я взяв домен, що далі») — «Так, я взяв до меншу далі.» Спосіб — Firebase Hosting (Docs/domain.md:
сайт 65 уже там, а балансувальник Google коштував би близько 18 доларів на місяць понад усе). Передати цей запит
Сонькові — питання власникові з картки 22 («доступ»).
