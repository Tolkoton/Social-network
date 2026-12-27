-- Словник (картка 27, Docs/architecture.md, «Словник»): код ніколи не перейменовується, змінити можна лише
-- назву (label) і фразу (phrase — лише коли код іде в речення ідеї). grp — група файла vocab/data (interests,
-- manners, times, …). version — версія словника, з якою рядок востаннє змінено; версія словника — найбільша
-- version, для порожньої таблиці — 0. Пише лише `vn vocab load` (ops/vocab.py).
CREATE TABLE code (
    code text PRIMARY KEY,
    label text NOT NULL,
    grp text NOT NULL,
    phrase text NULL,
    version int NOT NULL
);
