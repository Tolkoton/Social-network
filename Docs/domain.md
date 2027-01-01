# Постійний домен: connectbyinterests.com

Стан (2027-01-01): домен куплено (Namecheap). Картка 22 написала запит Сонькові `deploy/004-domain.md`; його ще не
виконано. Записи DNS додає власник сам за `Docs/dns.md`.

## Навіщо

Passkey людини прив'язаний до адреси сайту. Зараз сервер живе на тимчасовій адресі Google `*.run.app`. Якщо перші
учасники створять вітрини там, після переходу на домен їхні passkey не відкриють ці вітрини, і agents доведеться
підключати знову. Тому домен ставимо до першого справжнього учасника (Docs/architecture.md, «Домен вибираємо один
раз»). Дані dev стерто 2026-12-30 (deploy/012), тож переносити старі passkey нема чого.

## Дві адреси на одному домені

- **connectbyinterests.com** — відкритий сайт: вітрини, сторінки видів, Join, How it works. Це той самий сайт
  Firebase Hosting `connectbyinterests`, що зараз на `connectbyinterests.web.app` (картка 65). Готові файли, без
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
5. Окрема картка переводить профіль dev на домен (`BASE_URL` і `RP_ID` у `deploy/dev.toml`) і перевіряє
   `vn smoke --at prod`.

Профіль `vn --at prod` (`deploy/prod.toml`) уже тепер описує домен; до кроку 4 його адреси мовчать.
