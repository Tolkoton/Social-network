# Записи DNS для connectbyinterests.com (Namecheap)

Записи додає власник сам (2026-12-28: «За доменні записи я там потурбуюсь.»). Точні значення покаже Firebase, коли
Сонько додасть домени за `deploy/004-domain.md` (крок (г)); тоді окрема картка допише їх сюди в розділ «Що додати».
Доти нічого не міняти.

## Де це в Namecheap

Domain List → біля `connectbyinterests.com` кнопка **Manage** → вкладка **Advanced DNS** → розділ **Host Records**.
У полі **Host** пишеться лише початок імені: `@` — сам домен `connectbyinterests.com`, `app` — для
`app.connectbyinterests.com`. Повного імені домену в Host не писати: Namecheap додає його сам. TTL — Automatic.

## Що прибрати (заглушка Namecheap)

Зараз там стоять записи сторінки-заглушки (перевірено `dig` 2027-01-01). Вони заважатимуть записам Firebase:

| Тип | Host | Значення | Що це |
|---|---|---|---|
| A | `@` | 192.64.119.52 | сторінка-заглушка Namecheap на самому домені |
| CNAME | `www` | parkingpage.namecheap.com | сторінка-заглушка на www |

Якщо в Host Records є **URL Redirect Record** для `@` — теж прибрати. Прибирати ці записи — разом із додаванням
записів Firebase, не раніше: до того домен просто показує заглушку.

Записи пошти (MX `eforward…registrar-servers.com` і TXT `v=spf1 include:spf.efwd.registrar-servers.com ~all`) — це
переадресація пошти Namecheap. Firebase їм не заважає; лишити.

## Що додати

Заповнить окрема картка з відповіді Сонька на 004. Зазвичай Firebase просить:

- для `@` (відкритий сайт) — запис A на адресу Firebase і запис TXT, яким Firebase перевіряє, що домен ваш;
- для `app` (MCP і вхід) — запис A або CNAME на Firebase і такий самий TXT для `app`.

Після того як записи додано, Firebase сам видає сертифікат; це може тривати до доби.
