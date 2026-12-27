-- Сторінка входу (картка 10a). user_handle — user.id WebAuthn, з яким створено перший ключ вітрини (base64url):
-- з ним той самий учасник додасть другий ключ (Docs/page-words.md, «Мої програми»). backed_up — чи ключ
-- синхронізується (прапорець BS з authenticatorData): пишеться при створенні й при кожному вході.
-- Обидва NULL для рядків, створених раніше.
ALTER TABLE showcase ADD COLUMN user_handle text;
ALTER TABLE passkey ADD COLUMN backed_up boolean;
