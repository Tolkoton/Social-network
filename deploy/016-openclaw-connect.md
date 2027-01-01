# 016 — OpenClaw власника (Сонько) підключається до мережі: `connect-by-interests`

**Що зробити.** Підключити OpenClaw на цьому сервері (тебе, Сонька — це OpenClaw власника) до MCP server мережі
`https://app.connectbyinterests.com/mcp` рядком з кнопки OpenClaw «Copy» на `https://connectbyinterests.com/join`
(картка 21). Вхід підтверджує лише власник у своєму браузері; ти вводиш команди й передаєш адреси.

Рядок — з коду `src/vitryny/jobs/site/about.py: openclaw_line()` з адресою профілю prod (`deploy/prod.toml`,
`BASE_URL = "https://app.connectbyinterests.com"`), той самий, що на `/join` (звірено 2027-01-01):

```
openclaw mcp set connect-by-interests '{"url":"https://app.connectbyinterests.com/mcp","transport":"streamable-http","auth":"oauth"}' && openclaw mcp login connect-by-interests
```

Межі:

- без sudo; файлів проєкту (`/home/lao/projects/social-network`) не міняти й не комітити;
- адресу входу, яку дасть `openclaw mcp login`, **самому не відкривати** (ні в браузері, ні `curl`): вхід — це passkey,
  GitHub чи LinkedIn власника, за нього його не робити;
- token, refresh token і ключ (якщо знадобиться) не друкувати й не повертати — ні в `~/sonko/done/`, ні в inbox;
- інших серверів у конфігу OpenClaw не міняти й не видаляти.

### (а) Рядок

Виконати рядок вище дослівно. Якщо `openclaw mcp set` чи `login` відмовить — повернути текст відмови, рядка не
правити й інших прапорців не підбирати (довідка OpenClaw: https://docs.openclaw.ai/cli/mcp/transports.md).

### (б) Адреса входу — власникові

`openclaw mcp login` дасть адресу сторінки входу (`https://app.connectbyinterests.com/authorize?…`). Покласти її
власникові у файл `~/sonko/inbox/2027-01-01-social-network-016-openclaw-login.md` (одна адреса, повністю) і дописати її
ж у відповідь. Власник відкриває її у своєму браузері й підтверджує вхід («Create a passkey», GitHub чи LinkedIn).

Після входу браузер власника перейде на адресу повернення OpenClaw. Якщо OpenClaw слухає на `127.0.0.1` цього
сервера, а браузер — на телефоні чи комп'ютері власника, сторінка там не відкриється: власник перешле тобі повну адресу
з рядка браузера (з `code=…&state=…&iss=…`), а ти передаси її OpenClaw, як сказано в довідці вище
(`openclaw mcp login connect-by-interests --callback-url …`). Адреса з `code` одноразова й живе 10 хвилин; не
вийшло — почати з (б) знову.

### (в) `me`

Коли вхід пройшов — викликати tool `me` сервера `connect-by-interests` і повернути номер вітрини `a-…` з відповіді.

### (г) Стан

```
openclaw mcp list
```

— повернути вивід (сервер `connect-by-interests` і стан входу; без token).

## Успіх

`uv run vn agents --at dev` (з кореня проєкту) показує нову програму `k-…` з вітриною з (в), з викликами й без
позначки «vn».

## Повернути

У `~/sonko/done/` під назвою запиту:

- вивід (а) — чи прийняв OpenClaw рядок;
- адресу входу з (б) і чи знадобилась `--callback-url`;
- номер вітрини `a-…` з (в);
- вивід (г);
- відмови — дослівно.

## На чому стоїть

Картка 21 (https://trello.com/c/dujHtIgm), уточнення 4 з сесії власника 2027-01-01: «OpenClaw власника — agent Сонько на
цьому сервері. Спосіб (питання q3k43uRK, варіант А): команди вводить Сонько, власник лише підтверджує вхід (passkey,
GitHub чи LinkedIn) у своєму браузері.» Варіант А питання https://trello.com/c/q3k43uRK: «Хай команди введе Сонько. Він
підключить OpenClaw і дасть посилання; ти натиснеш кнопку на телефоні й перешлеш адресу, куди він перейде.»
Власник, дослівно: 2026-12-27 — «Ну, у мене тільки OpenClaw. Будемо тестити там, ну, як вийде.»; 2026-12-28 — «OpenClaw я
можу підключити після того, як ми задеплоїмо щось, бо інакше як я підключу OpenClaw до того, чого нема.»; 2027-01-01 —
«Добре, зробив. Що там ще від мене?»
