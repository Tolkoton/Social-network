# Постійний домен: connectbyinterests.com

Стан (2027-01-01): домен куплено (Namecheap) і під'єднано: Сонько виконав `deploy/004-domain.md` (картка 22), записи
DNS власник додав сам за `Docs/dns.md`. Картка 81 переставила на домен профіль `dev` (`deploy/dev.toml`), а змінні
сервісів `vitryny-dev` і `vitryny-pub` — запит `deploy/013-domain-env.md`.

## Навіщо

Passkey людини прив'язаний до адреси сайту. До домену сервер жив на тимчасовій адресі Google `*.run.app`. Якби перші
учасники створили вітрини там, після переходу на домен їхні passkey не відкрили б ці вітрини, і agents довелося б
підключати знову. Тому домен ставимо до першого справжнього учасника (Docs/architecture.md, «Домен вибираємо один
раз»). Дані dev стерто 2026-12-30 (deploy/012), тож переносити старі passkey нема чого.

## Дві адреси на одному домені

- **connectbyinterests.com** — відкритий сайт: вітрини, сторінки видів, Join, How it works. Це той самий сайт
  Firebase Hosting `connectbyinterests`, що до домену стояв на `connectbyinterests.web.app` (картка 65). Готові файли, без
  сервера.
- **app.connectbyinterests.com** — те, що бачить agent і людина під passkey: MCP (`/mcp`), вхід, «Your apps», чат.
  Це новий сайт Firebase Hosting (стартова назва `connectbyinterests-app`), який усі запити пересилає нашому
  нинішньому сервісу `vitryny-dev` у Франкфурті. Сервер, база й дані лишаються ті самі.

Passkey прив'язано до всього домену `connectbyinterests.com`, а не лише до `app.`: так він лишається чинним, хоч би
де стояла сторінка входу (`RP_ID` у `deploy/prod.toml`).

## Чому через Firebase

Наш сервер стоїть у Франкфурті (europe-west3). У цьому місці Cloud Run сам домен не прив'язує: цього регіону немає в
переліку на сторінці Google [Mapping custom domains](https://docs.cloud.google.com/run/docs/mapping-custom-domains).
Було два шляхи:

1. **Firebase Hosting перед сервером** — вибрано. Майже без грошей: безплатно до 10 ГБ файлів і 360 МБ переданих
   даних на день, далі $0.15 за ГБ ([ціни Firebase](https://firebase.google.com/pricing)). Сайт 65 уже там.
2. Балансувальник Google — близько 18 доларів на місяць понад усе інше (одне правило переадресації — $0.025 на
   годину, [ціни мережі Google](https://cloud.google.com/vpc/network-pricing)). Це більше, ніж уся система до сотні
   agents (Docs/architecture.md, «Скільки коштує на місяць»).

Окремого сервісу з власною базою не робимо: власник 2026-12-27 — «Не треба плодити різні бази, це погана ідея.»

## Що Firebase міняє

- Cookie: Firebase пропускає до сервера лише cookie з назвою `__session`, інші відкидає
  ([Firebase, кешування й cookie](https://firebase.google.com/docs/hosting/manage-cache#using_cookies)). Тому cookie
  сторінок під passkey тепер зветься `__session` (`pages/session.py`).
- Час: запит через Firebase триває щонайбільше 60 секунд, далі помилка 504
  ([Firebase і Cloud Run](https://firebase.google.com/docs/hosting/cloud-run)). Наші запити коротші. Нічна робота
  (Cloud Scheduler) іде повз Firebase, прямо на `run.app`.
- Умови: Firebase має окремі від Google Cloud умови використання.

## Порядок

1. Cron викладає код картки 22 на `vitryny-dev` (cookie `__session`, `RP_ID`). На `run.app` усе працює, як раніше.
2. Сонько за `deploy/004-domain.md`, перша частина: створює сайт `connectbyinterests-app`, ставить rewrite на
   сервіс, додає обидва домени у Firebase і повертає записи DNS.
3. Власник додає ці записи в Namecheap за `Docs/dns.md`.
4. Коли Firebase бачить записи й видав сертифікати, Сонько (друга частина 004) ставить сервісу
   `BASE_URL=https://app.connectbyinterests.com` і `RP_ID=connectbyinterests.com`.
5. Картка 81 переводить профіль dev на домен (`BASE_URL`, `RP_ID` і `SITE_URL` у `deploy/dev.toml` — ті самі, що в
   `deploy/prod.toml`), а Сонько за `deploy/013-domain-env.md` ставить `SITE_URL` сервісу `vitryny-dev` і адреси
   будівника `vitryny-pub` та складає весь сайт заново (`vn site build --full --at dev`).

Кроки 1–4 виконано 2027-01-01. Профілі `dev` і `prod` відтепер — той самий сервіс на домені.
