// Видалити себе з мережі (pages/delete.py, картка 56; слова — англійською, з <p data-state>). Без сторонніх
// бібліотек; байти WebAuthn ходять base64url.
//
// Екран після видалення (<main data-gone>): для кожного стертого ключа — PublicKeyCredential.signalUnknownCredential,
//   якщо метод є (менеджер ключів забуде ключ); більше нічого.
// Сторінка підтвердження. Немає PublicKeyCredential — стан unsupported, червоної кнопки немає (лишається «Back»).
//   Інакше — одразу POST /showcase/delete/options з печаткою form: challenge, rp id, timeout і печатка ceremony.
//   Не 200 (вхід минув) — «Time’s up. Sign in again.» і посилання на вхід. Вийшло — червона кнопка видима.
//   Сервер повернув сторінку з кодом (<main data-code>): absence — «This passkey no longer works…» і
//   signalUnknownCredential для ключа, яким щойно підписували (id — у sessionStorage); rejection — «You weren’t
//   signed in…».
//   Печатка ceremony живе data-lifetime секунд: за timeout до кінця сторінка тихо оновлюється, якщо вікно ключа не
//   відкрите.
// Клік «Delete forever»: navigator.credentials.get — перший await у кліку, allowCredentials — ключі цієї вітрини з
//   data-allow форми. Скасовано чи помилка — «You weren’t signed in…» (cancel); NotSupportedError чи SecurityError —
//   unsupported. Вдалося — форма на POST /showcase/delete.
"use strict";

(function () {
  const main = document.querySelector("main");
  if (!main) {
    return;
  }
  const remembered = "vitryny-delete-credential";

  function bytes(text) {
    const plain = atob(text.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((text.length + 3) % 4));
    return Uint8Array.from(plain, (c) => c.charCodeAt(0));
  }

  function text(buffer) {
    let plain = "";
    for (const b of new Uint8Array(buffer)) {
      plain += String.fromCharCode(b);
    }
    return btoa(plain).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }

  function signal(rpId, id) {
    if (id && window.PublicKeyCredential && typeof PublicKeyCredential.signalUnknownCredential === "function") {
      PublicKeyCredential.signalUnknownCredential({ rpId: rpId, credentialId: id }).catch(function () {});
    }
  }

  if (main.dataset.gone !== undefined) {
    for (const id of main.dataset.gone.split(" ")) {
      signal(main.dataset.rpId, id);
    }
    return;
  }

  const form = document.getElementById("delete-form");
  const button = document.getElementById("delete");
  const status = document.getElementById("status");
  const again = document.getElementById("again");
  if (!form || !button || !status || !again) {
    return;
  }
  let publicKey = null;
  let busy = false;

  function say(state) {
    const found = document.querySelector('p[data-state="' + state + '"]');
    status.textContent = found ? found.textContent : "";
    status.dataset.tone = "bad";
    status.focus();
  }

  function forget() {
    try {
      const id = window.sessionStorage.getItem(remembered);
      window.sessionStorage.removeItem(remembered);
      return id;
    } catch (error) {
      return null;
    }
  }

  if (!window.PublicKeyCredential || !navigator.credentials) {
    say("unsupported");
    return;
  }

  const code = main.dataset.code;
  const used = forget();
  if (code === "rejection") {
    say("cancel");
  }

  const allow = (form.dataset.allow || "")
    .split(" ")
    .filter(Boolean)
    .map(function (id) {
      return { type: "public-key", id: bytes(id) };
    });

  async function prepare() {
    let answer;
    try {
      answer = await fetch("/showcase/delete/options", {
        method: "POST",
        body: new URLSearchParams({ form: form.elements.form.value }),
        credentials: "same-origin",
      });
    } catch (error) {
      return false;
    }
    if (!answer.ok) {
      return false;
    }
    const given = await answer.json();
    form.elements.ceremony.value = given.ceremony;
    publicKey = {
      challenge: bytes(given.options.challenge),
      rpId: given.options.rpId,
      timeout: Number(given.options.timeout) || undefined,
      allowCredentials: allow,
      userVerification: "required",
    };
    if (code === "absence") {
      signal(publicKey.rpId, used);
      say("absence");
    }
    const left = Number(form.dataset.lifetime) * 1000 - (Number(given.options.timeout) || 0);
    if (left > 0) {
      window.setTimeout(function () {
        if (!busy) {
          location.reload();
        }
      }, left);
    }
    return true;
  }

  prepare().then(function (ready) {
    if (ready) {
      button.hidden = false;
      return;
    }
    again.hidden = false;
    say("expired");
  });

  button.addEventListener("click", async function () {
    if (!publicKey) {
      return;
    }
    busy = true;
    button.disabled = true;
    let made;
    try {
      made = await navigator.credentials.get({ publicKey: publicKey });
    } catch (error) {
      busy = false;
      button.disabled = false;
      if (error && (error.name === "NotSupportedError" || error.name === "SecurityError")) {
        button.hidden = true;
        say("unsupported");
        return;
      }
      say("cancel");
      return;
    }
    if (!made) {
      busy = false;
      button.disabled = false;
      say("cancel");
      return;
    }
    try {
      window.sessionStorage.setItem(remembered, made.id);
    } catch (error) {
      // без sessionStorage лише не буде signalUnknownCredential
    }
    const response = made.response;
    form.elements.credential.value = JSON.stringify({
      id: made.id,
      rawId: text(made.rawId),
      type: made.type,
      response: {
        clientDataJSON: text(response.clientDataJSON),
        authenticatorData: text(response.authenticatorData),
        signature: text(response.signature),
        userHandle: response.userHandle ? text(response.userHandle) : null,
      },
      clientExtensionResults: made.getClientExtensionResults(),
      authenticatorAttachment: made.authenticatorAttachment || null,
    });
    form.submit();
  });
})();
