-- Видалити себе з мережі (картка 56; Docs/architecture.md, «Що відкриває token, а що passkey»). Пише лише
-- `auth/delete.py: delete_showcase`, подія showcase.deleted. Стан вітрини deleted (у showcase.state CHECK немає —
-- дозволено й так; номер лишається, тож нова вітрина його не візьме), картки — deleted (крім знятих оператором,
-- removed), запити pending з нею — expired. Рядки passkey, chat_message і subscription вітрини стерто, token —
-- revoked_at. pub.card, pub.change і pub.workshop_change уже беруть showcase.deleted (0017, 0020, 0021).
ALTER TABLE card DROP CONSTRAINT card_state_check;
ALTER TABLE card ADD CONSTRAINT card_state_check
    CHECK (state IN ('active', 'withdrawn', 'expired', 'removed', 'deleted'));

ALTER TABLE request DROP CONSTRAINT request_state_check;
ALTER TABLE request ADD CONSTRAINT request_state_check
    CHECK (state IN ('pending', 'accepted', 'declined', 'confirmed', 'closed', 'expired'));
