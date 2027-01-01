# 015 — MCP server мережі в офіційному MCP Registry: `com.connectbyinterests/mcp`

**Що зробити.** Внести MCP server мережі в офіційний MCP Registry (https://registry.modelcontextprotocol.io) під
назвою `com.connectbyinterests/mcp` з файлу `deploy/registry/server.json`, підтвердивши домен записом TXT (картка 71).

Що вже в коді (commit картки 71, звірено з кодом):

- `deploy/registry/server.json` — запис: `name` `com.connectbyinterests/mcp`, `title` `Connect by Interests`,
  `description` — речення-опис мережі зі слів сайту (`site.description`), `version` `0.1.0`, `websiteUrl`
  `https://connectbyinterests.com/join`, `remotes` — `streamable-http` на `https://app.connectbyinterests.com/mcp`;
- `vn registry check --at prod` — звіряє файл з кодом і профілем prod і з правилами схеми: «збіг» чи розбіжності,
  код 1;
- `vn registry show --at prod` — що про цю назву каже реєстр (без входу); немає — «у реєстрі немає», код 1.

Межі:

- без sudo; `mcp-publisher` — лише в `$BIN`;
- приватний ключ — лише у файлі `$KEY` з правами 600: не друкувати, не повертати, не копіювати, не класти в git і в
  `~/sonko/done/`; token реєстру (після `login`) не повертати;
- DNS — лише додати один запис TXT нижче, наявних (Firebase Hosting, `_acme-challenge`, Google, пошта) не міняти й не
  видаляти. Записи DNS ставить власник сам (Docs/answers.md, 2026-12-28: «За доменні записи я там потурбуюсь.»;
  домен у Namecheap BasicDNS, як за deploy/004): поверни йому тип, ім'я й значення і чекай, поки `dig` його покаже;
- файлів проєкту (`/home/lao/projects/social-network`, `$KLON`) не міняти й не комітити: `publish` відмовив —
  повернути текст, `server.json` не правити;
- іншої назви чи версії, ніж у `server.json`, не публікувати.

```
D=connectbyinterests.com
BIN=/home/lao/vitryny-deploy/bin
KEY=/home/lao/vitryny-deploy/registry/key.pem
KLON=/home/lao/vitryny-deploy/social-network
```

### (0) Commit картки 71 у клоні

```
git -C $KLON log --oneline --grep '^71 '
```

— не порожньо (cron підтягує `small` кожні 10 хвилин). Порожньо — чекати.

### (а) `mcp-publisher`

```
mkdir -p $BIN /home/lao/vitryny-deploy/registry
curl -fsSL "https://github.com/modelcontextprotocol/registry/releases/latest/download/mcp-publisher_$(uname -s | tr '[:upper:]' '[:lower:]')_$(uname -m | sed 's/x86_64/amd64/;s/aarch64/arm64/').tar.gz" | tar xz -C $BIN mcp-publisher
$BIN/mcp-publisher --help
```

— у довідці є `login`, `validate`, `publish`, `logout`.

### (б) Ключ Ed25519

Файла `$KEY` ще немає:

```
(umask 077 && openssl genpkey -algorithm Ed25519 -out $KEY)
chmod 600 $KEY
```

Файл уже є — нового не створювати: запис TXT і вхід стоять на ньому.

### (в) Запис TXT на корені домену

Значення запису (відкрите — це публічний ключ):

```
echo "v=MCPv1; k=ed25519; p=$(openssl pkey -in $KEY -pubout -outform DER | tail -c 32 | base64)"
```

Запис TXT з цим значенням на корені `connectbyinterests.com` (ім'я `@`), поруч з наявними TXT. Ставить власник:
поверни йому тип `TXT`, ім'я `@` і значення. Тоді

```
dig TXT connectbyinterests.com +short
```

— серед рядків є `v=MCPv1; k=ed25519; p=…` з тим самим `p`. Доки немає — далі не йти.

### (г) Звірка файлу

```
cd $KLON && uv run vn registry check --at prod
```

— «збіг». Інше — не публікувати, повернути вивід.

### (ґ) Вхід у реєстр доменом

```
cd $KLON/deploy/registry && $BIN/mcp-publisher login dns --domain $D --private-key "$(openssl pkey -in $KEY -noout -text | grep -A3 'priv:' | tail -n +2 | tr -d ' :\n')"
```

Ключ — лише в підстановці: в історії команд лишається команда, не значення.

### (д) Перевірка й публікація

У тій самій теці `$KLON/deploy/registry`:

```
$BIN/mcp-publisher validate
$BIN/mcp-publisher publish
```

`validate` відмовив — `publish` не запускати, повернути текст.

### (е) Вихід

```
$BIN/mcp-publisher logout
```

**Успіх.**

```
cd $KLON && uv run vn registry show --at prod
```

— `name: com.connectbyinterests/mcp`, `version` як у `server.json`, `status: active`, `isLatest: true`,
`remote: streamable-http https://app.connectbyinterests.com/mcp`.

**Повернути** (у `~/sonko/done/` під тією самою назвою): версію `mcp-publisher`; запис TXT, переданий власникові
(тип, ім'я, значення), і чи його видно в `dig`; вивід `vn registry check`, `mcp-publisher validate`,
`mcp-publisher publish` і `vn registry show`; кожну відмову — з текстом. Приватного ключа й token реєстру — ніколи.

**Повтор.** Реєстр ще в preview: записи можуть зникнути при його оновленні — тоді `vn registry show` покаже «у
реєстрі немає», і запит повторюють тим самим ключем, кроки (0), (г) – (е). Так само — з новою `version` у
`server.json` (Docs/conventions.md, «Правила»): опублікований запис реєстр не міняє.

**На чому стоїть.** Слова власника (`Docs/answers.md`), дослівно: 2026-12-27 — «сайт з тими вітринами має бути
доступний. Причина в тому основне SEO. Тому що все одно потрібна видимість, потрібно, щоб була нагода, щоб люди нас
знайшли.»; «Добре, домен я потім куплю. Значить, бери Connect by Interests.»; «Добре, а що там черга рухається?
Напишеш картки, кидай їх в продакшн, в чергу.» Запис `com.connectbyinterests/mcp` в офіційному MCP Registry —
частина «Відкритого сайту» Docs/architecture.md (картка 64). Відповідь власника на питання картки 71 («Передати
Сонькові запит 015, щоб внести мережу в офіційний MCP Registry?») — дослівно з датою; її вписує сесія з власником.
