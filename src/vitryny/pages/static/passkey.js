// Кнопка «Створити вітрину» сторінки входу (pages/login.py): параметри з POST /passkey/new/options,
// navigator.credentials.create, відповідь телефона — у приховане поле credential і форма на POST /passkey/new.
// Без сторонніх бібліотек; байти WebAuthn ходять base64url. Людина скасувала — кнопка знову доступна.
"use strict";

(function () {
  const form = document.getElementById("login");
  const button = document.getElementById("create");
  if (!form || !button || !window.PublicKeyCredential) {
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

  button.addEventListener("click", async function () {
    button.disabled = true;
    try {
      const answer = await fetch("/passkey/new/options", {
        method: "POST",
        body: new URLSearchParams({ flow: form.elements.flow.value }),
        credentials: "same-origin",
      });
      if (!answer.ok) {
        throw new Error("options");
      }
      const given = await answer.json();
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
      form.submit();
    } catch (error) {
      button.disabled = false;
    }
  });
})();
