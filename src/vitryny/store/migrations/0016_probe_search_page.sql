-- Перевірочні вітрини (картка 42, уточнення 5): вітрини, які створили `vn login new` і canary в тій самій базі, що й
-- справжні люди. Позначає лише ops (`ops/probe.py`, подія ops.probe); люди приходять через OAuth і passkey зі своїх
-- програм — у них false. Пошук (`search/find.py`) вітрині з false карток перевірочних вітрин не віддає; сайт
-- (картка 65) бере цей самий стовпець.
ALTER TABLE showcase ADD COLUMN probe boolean NOT NULL DEFAULT false;

-- Сторінки видачі `search` (картка 42, уточнення 6): Agent Retrieval сторінок не має, лише число результатів, тож
-- курсор складає сервер. hash — sha256 рядка `next` (32 байти base64url, `ids.secret()`); showcase — вітрина, що
-- шукала (курсор лише для неї); cards і similarity — решта видачі після попередньої сторінки в порядку видачі, зі
-- схожістю за змістом 0–100. Слів запиту тут немає: їх сервер не зберігає. Строку немає (картка 73): решта — лише
-- номери й числа, а кожну картку наступна сторінка звіряє з базою наново.
CREATE TABLE search_page (
    hash text PRIMARY KEY,
    showcase text NOT NULL REFERENCES showcase,
    cards text[] NOT NULL,
    similarity int[] NOT NULL,
    created_at timestamptz NOT NULL
);
