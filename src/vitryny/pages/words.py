"""Слова сторінок для людей — лише погоджені (Docs/conventions.md, «Правила»; чернетка — Docs/page-words.md).

Розділи Docs/page-words.md «Слова для всіх сторінок», «Сторінка входу (OAuth)» і «Сторінки відмов входу» —
дослівно, за дорученням власника 2026-12-27 (Docs/answers.md; картки 10a і 10b): «Ту то логін. Візьми почитай
гайди по ux і зроби простий мінімум кнопок». Слова — англійською, колонка English тих самих розділів (картка 10c,
власник 2026-12-27: «на серваку воно має бути англійською для людей»); назва мережі — Connect by Interests (власник
2026-12-27, картка 10d), вона ж `<title>` сторінок; вітрина — point of interest (у множині points of interest).
Лапки навколо `{name}` — “ ”: `shown_name` прибирає й їх з назви програми. `{name}` і `{host}` — місця, які заповнює
сервер (`pages/frame.py: word`, значення екрановані; `{host}` у `login.address` і `login.returns` міняє на жирний
хост `pages/login.py: _host`).
"""

WORDS: dict[str, str] = {
    "site.title": "Connect by Interests",
    "login.title": "“{name}” wants access to Connect by Interests",
    "login.title_nameless": "An app wants access to Connect by Interests",
    "login.address": "App address: {host}",
    "login.returns": "Returns to: {host}",
    "login.this_device": "this device",
    "login.sentence": (
        "The app will be able to search for people, manage your points of interest, suggest ideas and vote for or"
        " against them on your behalf. It will ask to introduce you to someone only after you say yes. Access lasts"
        " until you turn it off."
    ),
    "login.create": "Create a passkey",
    "login.how": "Your phone or computer will ask for your face, fingerprint or screen lock — no password needed.",
    "login.one_key": "One passkey works for all your apps.",
    "login.existing_ask": "Already have a passkey?",
    "login.existing": "Sign in with a passkey",
    "login.stranger": "Don’t recognize this app? Close this page — nothing will be created.",
    "login.stranger_local": "Any app on this device can use this name. Not expecting to connect? Close this page.",
    "login.cancel_create": "Passkey not created. Please try again.",
    "login.cancel_get": (
        "You weren’t signed in. No passkey yet? Tap “Create a passkey”. Passkey on another device? In the sign-in"
        " window, choose another device."
    ),
    "login.absence": "This passkey no longer works. You can create a new one.",
    "login.again": (
        "Still not working? Tap “Copy address”, open Safari or Chrome and paste the address into the bar at the top."
    ),
    "login.unsupported": (
        "Passkeys don’t work here. Tap “Copy address”, open Safari or Chrome and paste the address into the bar at"
        " the top."
    ),
    "login.copy": "Copy address",
    "login.copied": "Address copied.",
    "login.copy_failed": "Couldn’t copy. Select the address below and copy it.",
    "login.noscript": "Sign-in doesn’t work here. Open this page in Safari or Chrome.",
    "login.preparing": "Getting ready…",
    "login.expired": "Time’s up. Nothing was created — tap “Start again”.",
    "login.unready": "Couldn’t get sign-in ready. Tap “Start again”.",
    "login.restart": "Start again",
    "refusal.client.title": "App not recognized",
    "refusal.client.line": "Go back to the chat the link came from and ask to connect again.",
    "refusal.request.title": "The app sent an invalid request",
    "refusal.request.line": "Go back to the chat and ask to connect again.",
    "refusal.login.title": "Sign-in failed",
    "refusal.login.line": "Nothing was created. Go back to the chat and ask to connect again.",
}
