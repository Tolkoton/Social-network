# 011 — підключені акаунти: програми GitHub, LinkedIn і Meta, секрети в Secret Manager і Cloud Run

Картка 74 (`src/vitryny/auth/accounts.py`, `src/vitryny/pages/accounts.py`). Людина на сторінці `/accounts`
підключає до свого номера `a-` GitHub, LinkedIn, Facebook чи Instagram — так довіра (картка 55) має з чого
початися. Картка 80: через GitHub, LinkedIn і Facebook можна ще й увійти — кнопки «Continue with GitHub»,
«Continue with LinkedIn», «Continue with Facebook» на сторінці входу agent (`/authorize`) і вході сторінок
(`/signin`), над кнопками passkey; Instagram входу не має (Meta пускає лише професійні акаунти). Код уже є; поки в
Cloud Run немає ID програм, кожен рядок `/accounts` каже «Not available yet», а кнопок входу через сервіси немає.

Цей файл написано, але не виконано: частина (а) — для власника (реєстрація програм у сервісах під його акаунтами),
частина (б) — для Сонька, після того як власник дасть ID і секрети.

```
P=vitryny-dev-481925
R=europe-west3
BASE=https://app.connectbyinterests.com     # BASE_URL: постійний домен (деплой 004, картка 22)
SITE=https://connectbyinterests.com         # SITE_URL: відкритий сайт на тому самому домені
```

Адреса повернення кожного сервісу — `BASE/accounts/<provider>/callback`, рівно так (без `/` у кінці). Вона **одна на
сервіс** і служить і входу, і підключенню (картка 80): окремої адреси для входу немає, реєструвати треба лише цю.

| Сервіс | Адреса повернення |
| --- | --- |
| GitHub | `BASE/accounts/github/callback` |
| LinkedIn | `BASE/accounts/linkedin/callback` |
| Facebook | `BASE/accounts/facebook/callback` |
| Instagram | `BASE/accounts/instagram/callback` |

Сервер бере в кожного сервісу лише постійний номер акаунта і зберігає не його, а HMAC-SHA256 від `сервіс:номер`
секретом `LINK_KEY`. Імені, пошти, фото, посилання на профіль і token не зберігає (Docs/architecture.md,
«Підключені акаунти»).

### (а) Власник: програми в сервісах

1. **GitHub — OAuth App** (https://github.com/settings/developers → OAuth Apps → New OAuth App; документація:
   https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/creating-an-oauth-app). Application name —
   Connect by Interests; Homepage URL — `SITE` (`https://connectbyinterests.com`); Authorization callback URL —
   `BASE/accounts/github/callback`. Device Flow не вмикати. Після створення — Client ID і «Generate a new client
   secret». Програму, зареєстровану раніше на адресу `run.app`, не створювати заново: у її Settings замінити Homepage
   URL і Authorization callback URL на ці.
2. **LinkedIn** (https://www.linkedin.com/developers/apps → Create app; документація:
   https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/sign-in-with-linkedin-v2). LinkedIn
   вимагає сторінку компанії: програму прив'язати до сторінки компанії **Connect by Interests** (якої немає —
   спершу створити її). Прив'язку потім не змінити. Products → **Sign In with LinkedIn using OpenID Connect**.
   Auth → Authorized redirect URLs — `BASE/accounts/linkedin/callback`. Звідти ж — Client ID і Primary Client Secret.
   Settings → **Verify**: LinkedIn дає посилання, яке відкриває адміністратор сторінки компанії (тобто власник) і
   підтверджує, що програма належить цій сторінці; без перевірки продукти програми можуть не ввімкнутися.
3. **Meta — одна програма для Facebook і Instagram** (https://developers.facebook.com/apps → Create app):
   - продукт **Facebook Login** (https://developers.facebook.com/docs/facebook-login/guides/advanced/manual-flow):
     Valid OAuth Redirect URIs — `BASE/accounts/facebook/callback`; дозвіл — лише `public_profile`;
   - продукт **Instagram API with Instagram Login** (Instagram → API setup with Instagram business login;
     https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/business-login):
     redirect URL — `BASE/accounts/instagram/callback`; дозвіл — лише `instagram_business_basic`. Meta з 4 грудня
     2024 відкриває стороннім сайтам лише професійні акаунти Instagram (бізнес чи автор), тож кнопка так і каже;
   - App settings → Basic: **App Domains** — `connectbyinterests.com`; Privacy Policy URL — `SITE/privacy` (картка
     69); User data deletion — Data deletion instructions URL — `SITE/privacy#connected-accounts` (картка 79: що
     зберігаємо, що через акаунт можна увійти, як відключити й як стерти все);
   - програму перевести з Development у **Live** (перемикач App Mode угорі; Meta просить для цього Privacy Policy URL
     і Data deletion URL з попереднього пункту). У Development увійти й підключитися можуть лише люди з ролями в самій
     програмі;
   - звідти: App ID і App Secret (Facebook) і окремо Instagram App ID і Instagram App Secret (вони на сторінці
     Instagram API setup, не ті самі, що App ID).

Власник передає Сонькові вісім значень (не в git і не в чат сесії): GitHub Client ID і secret, LinkedIn Client ID і
secret, Meta App ID і App Secret, Instagram App ID і App Secret.

### (б) Сонько: секрети й змінні Cloud Run

Межі: лише секрети з таблиці нижче й сервіс `vitryny-dev`; значень не друкувати; `gcloud config` не міняти; кожна
команда — з `--project $P`.

Назви секретів — з `[secrets]` у `deploy/dev.toml`:

| Змінна | Секрет у Secret Manager | Значення |
| --- | --- | --- |
| `GITHUB_CLIENT_ID` | `vitryny-dev-github-client-id` | від власника |
| `GITHUB_CLIENT_SECRET` | `vitryny-dev-github-client-secret` | від власника |
| `LINKEDIN_CLIENT_ID` | `vitryny-dev-linkedin-client-id` | від власника |
| `LINKEDIN_CLIENT_SECRET` | `vitryny-dev-linkedin-client-secret` | від власника |
| `META_APP_ID` | `vitryny-dev-meta-app-id` | від власника (Facebook) |
| `META_APP_SECRET` | `vitryny-dev-meta-app-secret` | від власника (Facebook) |
| `INSTAGRAM_APP_ID` | `vitryny-dev-instagram-app-id` | від власника |
| `INSTAGRAM_APP_SECRET` | `vitryny-dev-instagram-app-secret` | від власника |
| `LINK_KEY` | `vitryny-dev-link-key` | випадкові 32 байти (нижче) |

Кожен секрет — без нового рядка в кінці (`printf %s`):

```
printf %s "$ЗНАЧЕННЯ" | gcloud secrets create СЕКРЕТ --project $P --replication-policy user-managed \
  --locations $R --data-file=-
gcloud secrets add-iam-policy-binding СЕКРЕТ --project $P \
  --member serviceAccount:vitryny-run@$P.iam.gserviceaccount.com --role roles/secretmanager.secretAccessor
```

`LINK_KEY` — створити раз і ніколи не міняти (інший ключ — інші `key`, і той самий акаунт зможе підключитися вдруге):

```
head -c 32 /dev/urandom | base64 | tr -d '\n=' | tr '+/' '-_' | gcloud secrets create vitryny-dev-link-key \
  --project $P --replication-policy user-managed --locations $R --data-file=-
```

Тоді в Cloud Run (лише `--update-secrets`, не `--set-secrets`: той стирає `SIGNING_KEY`):

```
gcloud run services update vitryny-dev --region $R --project $P --update-secrets \
GITHUB_CLIENT_ID=vitryny-dev-github-client-id:latest,GITHUB_CLIENT_SECRET=vitryny-dev-github-client-secret:latest,\
LINKEDIN_CLIENT_ID=vitryny-dev-linkedin-client-id:latest,LINKEDIN_CLIENT_SECRET=vitryny-dev-linkedin-client-secret:latest,\
META_APP_ID=vitryny-dev-meta-app-id:latest,META_APP_SECRET=vitryny-dev-meta-app-secret:latest,\
INSTAGRAM_APP_ID=vitryny-dev-instagram-app-id:latest,INSTAGRAM_APP_SECRET=vitryny-dev-instagram-app-secret:latest,\
LINK_KEY=vitryny-dev-link-key:latest
```

Сервіс, для якого власник ще не дав значень, — пропустити разом із його рядками (його кнопка лишиться «Not
available yet»); `LINK_KEY` ставиться завжди.

**Успіх.** `uv run vn about --at dev --ready` з клону — «є» для кожного секрету з таблиці; на dev
`BASE/accounts` під сесією passkey має чотири кнопки «Connect GitHub», «Connect LinkedIn», «Connect Facebook»,
«Connect Instagram (professional accounts only)», а `BASE/signin` — три кнопки «Continue with GitHub», «Continue with
LinkedIn», «Continue with Facebook» над «Sign in with a passkey» (картка 80). Повернути: які секрети створено (назви, без значень), рядок
`gcloud run services describe vitryny-dev --region $R --project $P --format 'value(status.latestReadyRevisionName)'`
і вивід `vn about --at dev --ready` (рядки секретів).
