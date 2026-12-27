# Відповіді

Рядок: дата — питання чи запит — відповідь дослівно.

## Що відповів власник
2026-12-27 — локальна база (запит 001) — «Ні, не треба ставити локальну банку. Скажи Сонькові, хай покладе просто .env в проект і будеш мати доступ до повноцінної бази. Не треба плодити різні бази, це погана ідея.»
2026-12-27 — Google Cloud для пробної копії (сесія з власником назвала ціну: Cloud SQL близько 9,37 долара на місяць, решта — близько 0,2 долара до сотні agents; пробна копія буде відкрита в інтернет, бо agents приходять звідти, а пускає їх вхід через OAuth) — «Так, поїхали. Значить, Google Cloud. Сонька тобі дасть ключі. Або там все настроїть, він то вміє.»
2026-12-27 — сторінка входу (картка 10a; перед тим заперечення: ««У мене вже є вітрина» наче вся ідя в тому що люжина можезробити стільки вітрин скільки їй заманеться») — «Ту то логін. Візьми почитай гайди по ux і зроби простий мінімум кнопок». За цим дорученням у `pages/words.py` перейшли розділи Docs/page-words.md «Слова для всіх сторінок», «Сторінка входу (OAuth)» і «Сторінки відмов входу».

## Що відповів Сонько
2026-12-27 — .env з базою — проєкт vitryny-dev-481925 (номер 695209500099), увімкнено лише Cloud SQL Admin API; екземпляр vitryny-dev: PostgreSQL 16.16, db-f1-micro, europe-west3, cloudsql.iam_authentication=on, лише шифроване з'єднання й лише з адреси цього сервера; база vitryny, власник і користувач vitryny з паролем; .env (права 600): DATABASE_URL, GCP_PROJECT, REGION, CLOUDSQL_INSTANCE.
2026-12-27 — запит 002 — виконано: проєкт vitryny-dev-481925 (номер 695209500099); Cloud SQL vitryny-dev-481925:europe-west3:vitryny-dev; gemini-embedding-2 у europe-west3 недоступна (404 NOT_FOUND: Publisher model projects/vitryny-dev-481925/locations/europe-west3/publishers/google/models/gemini-embedding-2 was not found or your project does not have access to it), є лише в global; у europe-west3 доступна gemini-embedding-001, розмір вектора 3072; шість колекцій створено з розміром 3072; VS_ROLE roles/vectorsearch.dataObjectWriter; Token Creator на vitryny-ops дано sonny-subscriber@pocket-lawyer-431614.iam.gserviceaccount.com; vn about --ready --at dev — «є» скрізь, крім моделі (порожня).
