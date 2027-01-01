-- Вхід через Google (картка 84; Docs/architecture.md, «Підключені акаунти»): provider рядка account_link може бути й
-- google. Google — лише спосіб входу: до довіри (`rep/trust.py`) він не рахується. key — той самий HMAC-SHA256 hex від
-- `google:sub` секретом LINK_KEY.
ALTER TABLE account_link DROP CONSTRAINT account_link_provider_check;
ALTER TABLE account_link ADD CONSTRAINT account_link_provider_check
    CHECK (provider IN ('google', 'github', 'linkedin', 'facebook', 'instagram'));
