# 013 — адреси домену в змінних сервісів і новий сайт

**Що зробити.** Після запиту 004 (ґ) сервіс `vitryny-dev` уже має `BASE_URL=https://app.connectbyinterests.com` і
`RP_ID=connectbyinterests.com`, але `SITE_URL` у нього ще `https://connectbyinterests.web.app` (запит 009), а
будівник сайту `vitryny-pub` досі має `BASE_URL` на run.app і `SITE_URL` на web.app. Через це відкрита
https://connectbyinterests.com/join дає agents адресу MCP `https://vitryny-dev-gsusfflfya-ey.a.run.app/mcp`, а
посилання сайту ведуть на web.app. Картка 81 переставила `deploy/dev.toml` на домен; цей запит ставить ті самі
адреси в обидва сервіси й складає весь сайт заново.

Будівник бере адреси з двох змінних (звірено з кодом): `BASE_URL` — адреса MCP і входу на сторінках
(`out/values.py: Link`, `jobs/site/about.py`: кнопки «Add to Claude», Cursor, VS Code, рядок OpenClaw), `SITE_URL` —
canonical, sitemap, robots, llms.txt і посилання між сторінками (`out/values.py: SiteLink`). `RP_ID` будівник не
читає, але його змінні — рядки `[env]` з `deploy/dev.toml` (009 (г)), тож ставимо й `RP_ID`, щоб вони лишалися
такими самими. Інших змінних з адресою будівник не читає; `SCHEDULER_SA` і `audience` нічної роботи його не
стосуються.

Межі:

- кожна команда — з `--project $P`; `gcloud config` і ADC сервера не міняти;
- міняти лише названі змінні (`--update-env-vars`, не `--set-env-vars`): решта змінних, секрети, образ, ingress,
  IAM і service account сервісів лишаються;
- адреси `--uri` завдань Cloud Scheduler не чіпати: вони йдуть на run.app навмисно (005, 004 (ґ));
- `.env` і значень секретів не друкувати; файлів проєкту (`/home/lao/projects/social-network`, `$KLON`) не міняти й
  не комітити.

```
P=vitryny-dev-481925
R=europe-west3
KLON=/home/lao/vitryny-deploy/social-network
```

### (а) Адреса сайту в сервісі

```
gcloud run services update vitryny-dev --region $R --project $P \
  --update-env-vars SITE_URL=https://connectbyinterests.com
```

### (б) Адреси будівника

```
gcloud run services update vitryny-pub --region $R --project $P \
  --update-env-vars BASE_URL=https://app.connectbyinterests.com,SITE_URL=https://connectbyinterests.com,RP_ID=connectbyinterests.com
```

Перевірити, що стало:

```
for S in vitryny-dev vitryny-pub; do
  gcloud run services describe $S --region $R --project $P --format json \
    | python3 -c 'import json,sys; e={v["name"]:v.get("value") for v in json.load(sys.stdin)["spec"]["template"]["spec"]["containers"][0].get("env",[]) if v["name"] in ("BASE_URL","RP_ID","SITE_URL")}; print(e)'
done
```

Обидва мають показати `BASE_URL` `https://app.connectbyinterests.com`, `RP_ID` `connectbyinterests.com`,
`SITE_URL` `https://connectbyinterests.com`.

### (в) Весь сайт заново

Чекати, доки в `$KLON` є commit картки 81 (його підтягує `deploy.sh`):

```
git -C $KLON log -1 --format='%h %s'
grep -n '^SITE_URL\|^BASE_URL\|^RP_ID' $KLON/deploy/dev.toml
```

Рядок commit має починатися з `81`, а `deploy/dev.toml` — мати ті самі три адреси, що в (б). Тоді:

```
cd $KLON && uv run vn site build --full --at dev
```

Сайт складено з новими адресами — з цієї миті будівник `vitryny-pub` щохвилини бачить ту саму `SITE_URL` і не
просить `--full` знову.

**Успіх.** З `$KLON`:

```
uv run vn smoke --at dev                                                          # усі кроки «збіг»
uv run vn site get /join --at dev --find 'https://app.connectbyinterests.com/mcp' # «знайдено»
uv run vn site get /join --at dev --find 'run.app'                                # «немає»
uv run vn site get /join --at dev --find 'web.app'                                # «немає»
uv run vn site get / --at dev                                                     # код 200
```

**Повернути** (у `~/sonko/done/` під тією самою назвою): вивід перевірки з (б), рядок commit і адреси з (в), вивід
`vn site build --full --at dev`, вивід кожної команди «Успіху»; кожну команду, що відмовила, — з текстом помилки
Google.

**На чому стоїть.** Слова власника (`Docs/answers.md`), дослівно: 2026-12-27 — «Добре, домен я потім куплю.
Значить, бери Connect by Interests.»; 2027-01-01 — «Так, я взяв до меншу далі.» (голосом, сказано «я взяв домен, що
далі»); про /join — «Не треба інструкції, треба зразу коннект.» Домен під'єднано за 004; це продовження того самого
розгортання — лише змінні вже затверджених адрес.
