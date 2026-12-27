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
//
// «Disconnect» (картка 19), форма form.off у кожному рядку. Без скрипту кнопка рядка шле форму одразу. Зі скриптом
//   кнопка рядка відкриває в тому самому рядку блок підтвердження (рамка), фокус — на його тексті; «Cancel» ховає
//   блок і повертає фокус на кнопку рядка. Головна «Disconnect» шле форму через fetch (POST /agents/off, форма
//   urlencoded, same-origin); поки йде запит, обидві кнопки неактивні. Відповідь 200 після переходу на /agents (303)
//   — рядок зникає, а в #status (згори, у рамці) — «“…” has been disconnected.» з data-done рядка, фокус на ньому.
//   Будь-що інше (сесія минула — сторінка входу з data-code="token"; програму вже вимкнено — absence; мережа) —
//   та сама форма звичайним відправленням: людина бачить сторінку сервера. Печатка form живе data-lifetime секунд:
//   далі сторінка тихо оновлюється, якщо підтвердження не відкрите.
"use strict";

(function () {
  const status = document.getElementById("status");
  const forms = document.querySelectorAll("form.off");
  if (!status || forms.length === 0) {
    return;
  }
  let open = 0;

  function plain(form) {
    form.dataset.plain = "1";
    HTMLFormElement.prototype.submit.call(form);
  }

  forms.forEach(function (form) {
    const row = form.querySelector("button[data-off]");
    const confirm = form.querySelector("[data-confirm]");
    const ask = form.querySelector("[data-ask]");
    const yes = form.querySelector("button[data-yes]");
    const cancel = form.querySelector("button[data-cancel]");
    const done = form.querySelector("[data-done]");
    if (!row || !confirm || !ask || !yes || !cancel || !done) {
      return;
    }

    function close() {
      if (!confirm.hidden) {
        open -= 1;
      }
      confirm.hidden = true;
      row.hidden = false;
    }

    row.addEventListener("click", function (event) {
      event.preventDefault();
      if (confirm.hidden) {
        open += 1;
      }
      row.hidden = true;
      confirm.hidden = false;
      ask.focus();
    });

    cancel.addEventListener("click", function () {
      close();
      row.focus();
    });

    form.addEventListener("submit", async function (event) {
      if (form.dataset.plain) {
        return;
      }
      event.preventDefault();
      if (confirm.hidden) {
        return;
      }
      yes.disabled = true;
      cancel.disabled = true;
      let answer = null;
      try {
        answer = await fetch(form.action, {
          method: "POST",
          body: new URLSearchParams(new FormData(form)),
          credentials: "same-origin",
          redirect: "follow",
        });
      } catch (error) {
        answer = null;
      }
      const home = new URL("/agents", location.href).href;
      if (answer && answer.ok && answer.redirected && answer.url === home) {
        open -= 1;
        const item = form.closest("li");
        const list = item ? item.parentElement : null;
        status.textContent = done.textContent;
        status.dataset.tone = "";
        if (item) {
          item.remove();
        }
        if (list && list.children.length === 0) {
          list.remove();
        }
        status.focus();
        return;
      }
      plain(form);
    });
  });

  const lifetime = Number(forms[0].dataset.lifetime) * 1000;
  if (lifetime > 0) {
    window.setTimeout(function () {
      if (open === 0) {
        location.reload();
      }
    }, lifetime - 60000);
  }
})();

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
