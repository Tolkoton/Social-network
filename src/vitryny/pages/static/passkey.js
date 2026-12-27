// Кнопки сторінки входу (pages/login.py). «Створити вітрину»: параметри з POST /passkey/new/options,
// navigator.credentials.create, відповідь телефона — у приховане поле credential і форма на POST /passkey/new.
// «У мене вже є вітрина»: POST /passkey/existing/options, navigator.credentials.get (allowCredentials порожній —
// телефон сам пропонує passkey), та сама форма на POST /passkey/existing.
// Без сторонніх бібліотек; байти WebAuthn ходять base64url. Людина скасувала — кнопки знову доступні.
"use strict";

(function () {
  const form = document.getElementById("login");
  const button = document.getElementById("create");
  const existing = document.getElementById("existing");
  if (!form || !button || !existing || !window.PublicKeyCredential) {
    return;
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

  function hold(busy) {
    button.disabled = busy;
    existing.disabled = busy;
  }

  async function ask(path) {
    const answer = await fetch(path, {
      method: "POST",
      body: new URLSearchParams({ flow: form.elements.flow.value }),
      credentials: "same-origin",
    });
    if (!answer.ok) {
      throw new Error("options");
    }
    return answer.json();
  }

  button.addEventListener("click", async function () {
    hold(true);
    try {
      const given = await ask("/passkey/new/options");
      const options = given.options;
      const publicKey = Object.assign({}, options, {
        challenge: bytes(options.challenge),
        user: Object.assign({}, options.user, { id: bytes(options.user.id) }),
        excludeCredentials: [],
      });
      const made = await navigator.credentials.create({ publicKey: publicKey });
      const response = made.response;
      form.elements.ceremony.value = given.ceremony;
      form.elements.credential.value = JSON.stringify({
        id: made.id,
        rawId: text(made.rawId),
        type: made.type,
        response: {
          clientDataJSON: text(response.clientDataJSON),
          attestationObject: text(response.attestationObject),
          transports: typeof response.getTransports === "function" ? response.getTransports() : [],
        },
        clientExtensionResults: made.getClientExtensionResults(),
        authenticatorAttachment: made.authenticatorAttachment || null,
      });
      form.action = "/passkey/new";
      form.submit();
    } catch (error) {
      hold(false);
    }
  });

  existing.addEventListener("click", async function () {
    hold(true);
    try {
      const given = await ask("/passkey/existing/options");
      const options = given.options;
      const publicKey = Object.assign({}, options, {
        challenge: bytes(options.challenge),
        allowCredentials: [],
      });
      const made = await navigator.credentials.get({ publicKey: publicKey });
      const response = made.response;
      form.elements.ceremony.value = given.ceremony;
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
      form.action = "/passkey/existing";
      form.submit();
    } catch (error) {
      hold(false);
    }
  });
})();
