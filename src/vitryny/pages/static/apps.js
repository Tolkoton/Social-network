// Сторінка «Your apps» (pages/agents.py): кнопка «Add a passkey on another device». Без сторонніх бібліотек;
// байти WebAuthn ходять base64url.
//
// Завантаження: немає PublicKeyCredential — кнопки немає, стан unsupported. Інакше параметри — з data- форми:
//   challenge, rp id і назва, user.id (showcase.user_handle тієї самої людини), ім'я ключа, excludeCredentials
//   (ключі цієї людини через пробіл), timeout. Сторінка з <main data-code="rejection"> (сервер ключа не прийняв) —
//   «Passkey not created. Please try again.» у рядку стану, фокус на ньому. Печатка живе data-lifetime секунд: за
//   timeout до кінця сторінка тихо оновлюється, якщо вікно ключа не відкрите.
// Клік: navigator.credentials.create — перший await у кліку, без uiMode і mediation, resident key і user
//   verification required, ES256 і RS256, attestation none. Скасовано чи будь-яка помилка (і InvalidStateError —
//   ключ уже на цьому пристрої) — «Passkey not created…»: окремого рядка для цього випадку немає, доки його не
//   перевірено на справжніх телефонах (уточнення 2 картки 18). NotSupportedError чи SecurityError — unsupported.
//   Вдалося — форма на POST /passkey/add; сервер повертає на /agents (303).
"use strict";

(function () {
  const form = document.getElementById("add-form");
  const actions = document.getElementById("actions");
  const button = document.getElementById("add");
  const status = document.getElementById("status");
  const main = document.querySelector("main");
  if (!form || !actions || !button || !status || !main) {
    return;
  }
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

  if (!window.PublicKeyCredential || !navigator.credentials) {
    say("unsupported");
    return;
  }

  const exclude = (form.dataset.exclude || "").split(" ").filter(Boolean);
  const publicKey = {
    rp: { id: form.dataset.rpId, name: form.dataset.rpName },
    user: { id: bytes(form.dataset.user), name: form.dataset.name, displayName: form.dataset.name },
    challenge: bytes(form.dataset.challenge),
    pubKeyCredParams: [
      { type: "public-key", alg: -7 },
      { type: "public-key", alg: -257 },
    ],
    timeout: Number(form.dataset.timeout) || undefined,
    excludeCredentials: exclude.map((id) => ({ type: "public-key", id: bytes(id) })),
    authenticatorSelection: { residentKey: "required", requireResidentKey: true, userVerification: "required" },
    attestation: "none",
  };

  if (main.dataset.code === "rejection") {
    say("cancel");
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
      made = await navigator.credentials.create({ publicKey: publicKey });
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
    const response = made.response;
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
  });
})();
