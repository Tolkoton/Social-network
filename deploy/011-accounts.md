# 011 — підключені акаунти: програми Google, GitHub, LinkedIn і Meta, секрети в Secret Manager і Cloud Run

Картка 74 (`src/vitryny/auth/accounts.py`, `src/vitryny/pages/accounts.py`). Людина на сторінці `/accounts`
підключає до свого номера `a-` GitHub, LinkedIn, Facebook чи Instagram — так довіра (картка 55) має з чого
початися. Картка 80: через GitHub, LinkedIn і Facebook можна ще й увійти — кнопки «Continue with GitHub»,
«Continue with LinkedIn», «Continue with Facebook» на сторінці входу agent (`/authorize`) і вході сторінок
(`/signin`), над кнопками passkey; Instagram входу не має (Meta пускає лише професійні акаунти). Картка 84: перша
кнопка — «Continue with Google»; Google — лише вхід, довіри не дає (на `/accounts` під назвою «For signing in only:
it doesn’t add to your trust.»). Код уже є; поки в Cloud Run немає ID програм, кожен рядок `/accounts` каже «Not
available yet», а кнопок входу через сервіси немає. Сервіс, чиїх значень власник не дав, так і лишається.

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
| Google | `BASE/accounts/google/callback` |
| GitHub | `BASE/accounts/github/callback` |
| LinkedIn | `BASE/accounts/linkedin/callback` |
| Facebook | `BASE/accounts/facebook/callback` |
| Instagram | `BASE/accounts/instagram/callback` |

Сервер бере в кожного сервісу лише постійний номер акаунта (у Google — `sub` з ID token, scope лише `openid`) і зберігає не його, а HMAC-SHA256 від `сервіс:номер`
секретом `LINK_KEY`. Імені, пошти, фото, посилання на профіль і token не зберігає (Docs/architecture.md,
«Підключені акаунти»).

### (а) Власник: програми в сервісах

Кожен пункт — окремо: що власник не зробив (картка 84: Facebook поки пропущено — Meta вимагає перевірки бізнесу),
того сервісу просто не буде на сторінках.

1. **Google** (https://console.cloud.google.com/auth/overview?project=vitryny-dev-481925 — Google Auth Platform у
   проєкті `vitryny-dev-481925`; документація: https://developers.google.com/identity/openid-connect/openid-connect):
   - **Branding**: App name — `Connect by Interests`; User support email — своя пошта; Application home page — `SITE`
     (`https://connectbyinterests.com`); Application privacy policy link — `SITE/privacy`; Authorized domains —
     `connectbyinterests.com`; Developer contact — своя пошта. **Логотипа не додавати**: логотип вмикає перевірку
     Google;
   - **Audience**: User type — **External**; тоді **Publish app** (стан **In production**). Для `openid` перевірки
     Google немає; у стані Testing увійти змогли б лише додані тестові люди;
   - **Data Access** нічого не додавати: сервер просить лише `openid` (номер акаунта, без імені й пошти);
   - **Clients → Create client** → Application type — **Web application**; Name — `Connect by Interests`; Authorized
     redirect URIs — `BASE/accounts/google/callback` (рівно так). Authorized JavaScript origins не потрібні;
   - після **Create** — **Client ID** і **Client secret** (secret видно лише тоді: скопіювати одразу чи створити
     новий у самому клієнті). Обидва — Сонькові.
2. **GitHub — OAuth App** (https://github.com/settings/developers → OAuth Apps → New OAuth App; документація:
   https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/creating-an-oauth-app). Application name —
   Connect by Interests; Homepage URL — `SITE` (`https://connectbyinterests.com`); Authorization callback URL —
   `BASE/accounts/github/callback`. Device Flow не вмикати. Після створення — Client ID і «Generate a new client
   secret». Програму, зареєстровану раніше на адресу `run.app`, не створювати заново: у її Settings замінити Homepage
   URL і Authorization callback URL на ці.
3. **LinkedIn** (https://www.linkedin.com/developers/apps → Create app; документація:
   https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/sign-in-with-linkedin-v2). LinkedIn
   вимагає сторінку компанії: програму прив'язати до сторінки компанії **Connect by Interests** (якої немає —
   спершу створити її). Прив'язку потім не змінити. Products → **Sign In with LinkedIn using OpenID Connect**.
   Auth → Authorized redirect URLs — `BASE/accounts/linkedin/callback`. Звідти ж — Client ID і Primary Client Secret.
   Settings → **Verify**: LinkedIn дає посилання, яке відкриває адміністратор сторінки компанії (тобто власник) і
   підтверджує, що програма належить цій сторінці; без перевірки продукти програми можуть не ввімкнутися.
4. **Meta — одна програма для Facebook і Instagram** (https://developers.facebook.com/apps → Create app):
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

Власник передає Сонькові (не в git і не в чат сесії) ID і секрет кожної програми, яку створив: Google Client ID і
secret, GitHub Client ID і secret, LinkedIn Client ID і secret, Meta App ID і App Secret, Instagram App ID і App
Secret — до десяти значень. Чого власник не передав, того немає.

### (б) Сонько: секрети й змінні Cloud Run

Межі: лише секрети з таблиці нижче й сервіс `vitryny-dev`; значень не друкувати; `gcloud config` не міняти; кожна
команда — з `--project $P`.

Назви секретів — з `[secrets]` у `deploy/dev.toml`:

| Змінна | Секрет у Secret Manager | Значення |
| --- | --- | --- |
| `GOOGLE_CLIENT_ID` | `vitryny-dev-google-client-id` | від власника |
| `GOOGLE_CLIENT_SECRET` | `vitryny-dev-google-client-secret` | від власника |
| `GITHUB_CLIENT_ID` | `vitryny-dev-github-client-id` | від власника |
| `GITHUB_CLIENT_SECRET` | `vitryny-dev-github-client-secret` | від власника |
| `LINKEDIN_CLIENT_ID` | `vitryny-dev-linkedin-client-id` | від власника |
| `LINKEDIN_CLIENT_SECRET` | `vitryny-dev-linkedin-client-secret` | від власника |
| `META_APP_ID` | `vitryny-dev-meta-app-id` | від власника (Facebook) |
| `META_APP_SECRET` | `vitryny-dev-meta-app-secret` | від власника (Facebook) |
| `INSTAGRAM_APP_ID` | `vitryny-dev-instagram-app-id` | від власника |
| `INSTAGRAM_APP_SECRET` | `vitryny-dev-instagram-app-secret` | від власника |
| `LINK_KEY` | `vitryny-dev-link-key` | випадкові 32 байти (нижче) |

**Лише передане.** Створювати в Secret Manager і ставити в `--update-secrets` лише ті пари, значення яких власник
передав. Чого не передано (наприклад, Facebook чи Instagram), того секрету не створювати й у команду не ставити:
Cloud Run не візьме посилання на секрет, якого немає, і ревізія не підніметься. Тоді змінна порожня, і сервісу на
сторінках немає («Not available yet», кнопки входу немає). `LINK_KEY` — як було: створюється раз і ставиться завжди.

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

Міграція 0030 (картка 84: `account_link` приймає `google`) — до нової ревізії, як і кожна (deploy/003):

```
uv run vn db migrate --at dev
```

Тоді в Cloud Run (лише `--update-secrets`, не `--set-secrets`: той стирає `SIGNING_KEY`). Повний рядок — коли
передано все; рядки сервісів, яких не передано, прибрати (правило «Лише передане» вище):

```
gcloud run services update vitryny-dev --region $R --project $P --update-secrets \
GOOGLE_CLIENT_ID=vitryny-dev-google-client-id:latest,GOOGLE_CLIENT_SECRET=vitryny-dev-google-client-secret:latest,\
GITHUB_CLIENT_ID=vitryny-dev-github-client-id:latest,GITHUB_CLIENT_SECRET=vitryny-dev-github-client-secret:latest,\
LINKEDIN_CLIENT_ID=vitryny-dev-linkedin-client-id:latest,LINKEDIN_CLIENT_SECRET=vitryny-dev-linkedin-client-secret:latest,\
META_APP_ID=vitryny-dev-meta-app-id:latest,META_APP_SECRET=vitryny-dev-meta-app-secret:latest,\
INSTAGRAM_APP_ID=vitryny-dev-instagram-app-id:latest,INSTAGRAM_APP_SECRET=vitryny-dev-instagram-app-secret:latest,\
LINK_KEY=vitryny-dev-link-key:latest
```

Сервіс, для якого власник ще не дав значень, — пропустити разом із його рядками (його кнопка лишиться «Not
available yet»); `LINK_KEY` ставиться завжди. Передане пізніше — той самий крок лише для нових пар.

**Успіх.** `uv run vn about --at dev --ready` з клону — «є» для кожного переданого секрету й `LINK_KEY` (непередані
— «немає», так і має бути); на dev `BASE/accounts` під сесією passkey має кнопку «Connect …» для кожного переданого
сервісу (Google — «Connect Google» під «For signing in only: it doesn’t add to your trust.»; Instagram — «Connect
Instagram (professional accounts only)»), решта — «Not available yet»; `BASE/signin` — «Continue with …» для кожного
переданого сервісу входу, першою «Continue with Google», над «Sign in with a passkey» (картки 80, 84). Повернути: які секрети створено (назви, без значень), рядок
`gcloud run services describe vitryny-dev --region $R --project $P --format 'value(status.latestReadyRevisionName)'`
і вивід `vn about --at dev --ready` (рядки секретів).

**На чому стоїть.** Слова власника (`Docs/answers.md`), дослівно: 2026-12-28 (картка 74) — «Можливо, можна
підключити якось свій LinkedIn або GitHub, або Facebook, або щось, щоб мати не нульову довіру.» і «어, давай GitHub и
LinkedIn, и Facebook, и Instagram.»; 2027-01-01 (картка 80) — «Так, роби входи через GitHub, LinkedIn і Facebook»;
2027-01-01 (картка 84) — «Вхід Google аккаунтом додай.», про довіру — «Залишаю поки що так, як є.» Програми в
сервісах реєструє власник сам (частина (а)); Сонько ставить лише передані значення.
