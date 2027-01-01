-- Вхід через GitHub, LinkedIn і Facebook (картка 80; Docs/architecture.md, «Підключені акаунти»). Разовий `state`
-- переходу до сервісу для входу — рядок token kind `signin` (kind без CHECK, 0004): showcase NULL (вітрину дає сервіс),
-- resource — сервіс, challenge — sha256 cookie браузера, з якого людина пішла до сервісу, client — програма agent, що
-- чекає на `/authorize` (для сторінок — NULL). pending — куди вести після входу: печатка запиту authorize
-- (`auth/flow.py: seal`) для agent чи шлях `next` для сторінок. Пише й читає лише `auth/accounts.py`. В інших kind — NULL.
ALTER TABLE token ADD COLUMN pending text NULL;
