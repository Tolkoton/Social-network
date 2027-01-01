// Вхід на сторінки під ключем (pages/session.py; слова — англійською, з <p data-state>). Без сторонніх бібліотек;
// байти WebAuthn ходять base64url.
//
// Завантаження: немає PublicKeyCredential — стан unsupported («Sign-in doesn’t work here…»), кнопки немає.
//   Інакше параметри беремо одразу з data- форми (challenge, rp id, timeout): запиту до сервера перед кліком немає.
//   Якщо сервер повернув сторінку з кодом (<main data-code>), у рядок стану — його рядок, фокус на рядку:
//   absence — «This passkey no longer works…» і signalUnknownCredential для ключа, яким щойно входили (id ключа
//   скрипт сам кладе в sessionStorage перед відправкою: сервер чужого рядка на сторінку не повертає); rejection —
//   «You weren’t signed in…» (крім data-provider: вхід через сервіс не вдався, речення про сервіс уже в #said від
//   сервера, картка 85); token — «Time’s up. Sign in again.».
//   Печатка живе data-lifetime секунд: за timeout до кінця сторінка тихо оновлюється (нова печатка), якщо вікно
//   ключа не відкрите.
// Клік «Sign in with a passkey»: navigator.credentials.get — перший await у кліку (Safari відкриває Face ID лише в
//   жесті людини), звичайне модальне вікно: без uiMode і mediation, allowCredentials порожній. Скасовано чи
//   помилка — «You weren’t signed in…» (cancel); NotSupportedError чи SecurityError — unsupported і кнопка
//   ховається. Вдалося — форма на POST /signin; сервер повертає людину на ту саму адресу (303) або цю сторінку з
//   кодом.
// Стани — у #status (role=status): textContent рядка <p data-state>, невдачі з data-tone="bad"; фокус на рядку.
"use strict";

(function () {
  const form = document.getElementById("signin-form");
  const actions = document.getElementById("actions");
  const button = document.getElementById("signin");
  const status = document.getElementById("status");
  const main = document.querySelector("main");
  if (!form || !actions || !button || !status || !main) {
    return;
  }
  const remembered = "vitryny-signin-credential";
  let busy = false;

  function line(state) {
    const found = document.querySelector('p[data-state="' + state + '"]');
    return found ? found.textContent : "";
  }

  function say(state) {
    status.textContent = line(state);
    status.dataset.tone = "bad";
    status.focus();
  }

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

  const rpId = form.dataset.rpId;
  const publicKey = {
    challenge: bytes(form.dataset.challenge),
    rpId: rpId,
    timeout: Number(form.dataset.timeout) || undefined,
    allowCredentials: [],
    userVerification: "required",
  };

  const code = main.dataset.code;
  const used = forget();
  if (code === "absence") {
    if (used && typeof PublicKeyCredential.signalUnknownCredential === "function") {
      PublicKeyCredential.signalUnknownCredential({ rpId: rpId, credentialId: used }).catch(function () {});
    }
    say("absence");
  } else if (code === "rejection" && !main.dataset.provider) {
    say("cancel");
  } else if (code === "token") {
    say("expired");
  }

  const left = Number(form.dataset.lifetime) * 1000 - (Number(form.dataset.timeout) || 0);
  if (left > 0) {
    window.setTimeout(function () {
      if (!busy) {
        location.reload();
      }
    }, left);
  }
  actions.hidden = false;

  button.addEventListener("click", async function () {
    busy = true;
    button.disabled = true;
    let made;
    try {
      made = await navigator.credentials.get({ publicKey: publicKey });
    } catch (error) {
      busy = false;
      button.disabled = false;
      if (error && (error.name === "NotSupportedError" || error.name === "SecurityError")) {
        actions.hidden = true;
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
