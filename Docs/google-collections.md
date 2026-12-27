# Чернетка: питання до підтримки Google про кількість колекцій

Стан: чернетка картки 03. Надіслати може лише власник (Google Cloud Console → Support → Create case, або форма квот). Відповідь Google — дослівно з датою в Docs/answers.md.

Навіщо: кожен тип власних вітрин, що виріс (`v.type_showcases` вітрин від `v.type_agents` різних agents), отримує окрему колекцію, тож колекцій ставатиме більше, а на сторінці лімітів Agent Retrieval їхнього числа немає (Docs/architecture.md, «Відкриті питання»).

## Текст англійською

> **Subject:** Agent Retrieval (Vector Search 2.0): maximum number of collections per project in europe-west3
>
> Hello,
>
> We are building a small application on Agent Retrieval (formerly Vector Search 2.0) in one Google Cloud project, in the europe-west3 (Frankfurt) region. We keep each kind of item in its own collection, and we plan to create a new collection whenever a user-defined category grows large enough, so the number of collections will grow over time. The quotas and limits page does not list a limit on the number of collections.
>
> Could you please tell us:
>
> 1. How many Agent Retrieval collections can one project have in europe-west3?
> 2. Can this limit be raised, and if so, how do we request an increase?
>
> Thank you.

## Переклад для власника

> **Тема:** Agent Retrieval (Vector Search 2.0): найбільша кількість колекцій на проєкт у europe-west3
>
> Добрий день,
>
> Ми будуємо невелику програму на Agent Retrieval (раніше Vector Search 2.0) в одному проєкті Google Cloud, у регіоні europe-west3 (Франкфурт). Кожен вид об'єктів тримаємо в окремій колекції й плануємо створювати нову колекцію щоразу, коли категорія, яку завели користувачі, виростає досить великою, тож колекцій з часом ставатиме більше. На сторінці квот і лімітів межі на кількість колекцій немає.
>
> Підкажіть, будь ласка:
>
> 1. Скільки колекцій Agent Retrieval може мати один проєкт у europe-west3?
> 2. Чи можна цю межу підняти, і якщо так, то як попросити більше?
>
> Дякуємо.
