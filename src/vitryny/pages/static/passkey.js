// Сторінка входу (pages/login.py). Без сторонніх бібліотек; байти WebAuthn ходять base64url.
//
// Крок 0, завантаження. Немає PublicKeyCredential — стан «Тут ключі доступу не працюють» і «Скопіювати адресу».
//   Інакше одразу беремо параметри обох видів: POST /passkey/new/options і POST /passkey/existing/options (форма
//   з flow). Не вийшло — «Не вдалося підготувати вхід» і «Почати знову». getClientCapabilities (де є) — лише щоб
//   сказати «тут не працює», коли браузер прямо каже, що немає ні ключів пристрою, ні телефона поруч. Далі
//   показуємо #actions і заводимо таймер: data-lifetime форми мінус найбільший timeout параметрів — щоб печатка не
//   минула посеред дотику. Час вийшов — кнопки ховаються, «Час вийшов.» і «Почати знову».
// Крок 1, «Створити ключ доступу»: navigator.credentials.create — перший await у кліку (Safari відкриває Face ID
//   лише в жесті людини), без uiMode і mediation. Відповідь — у credential, форма на POST /passkey/new.
// Крок 2, «Увійти з ключем доступу»: navigator.credentials.get з порожнім allowCredentials — так само першим await.
// Крок 3: перед відправкою — POST /passkey/existing/known (flow і id ключа). «Ні» — signalUnknownCredential (де є),
//   щоб телефон прибрав ключ, і стан «Цей ключ доступу більше не працює. Можна створити новий.»
// Крок 4: форма на POST /passkey/existing; сервер повертає людину в програму (303) або сторінку «Вхід не вдався».
// Крок 5, невдачі: скасовано — свій рядок для створення й для входу; дві невдачі поспіль — дописуємо «Не виходить —
//   скопіюй адресу…» і показуємо «Скопіювати адресу». Копіювання не вдалося — адреса з'являється текстом.
// Стани — у #status (role=status): textContent рядка <p data-state>. Під час запиту кнопки неактивні.
// «Почати знову» — location.reload(): нова сторінка, нова печатка.
"use strict";

(function () {
  const form = document.getElementById("login");
  const actions = document.getElementById("actions");
  const create = document.getElementById("create");
  const existing = document.getElementById("existing");
  const status = document.getElementById("status");
  const copy = document.getElementById("copy");
  const address = document.getElementById("address");
  const restart = document.getElementById("restart");
  if (!form || !actions || !create || !existing || !status || !copy || !address || !restart) {
    return;
  }
  let failures = 0;
  let finished = false;

  function line(state) {
    const found = document.querySelector('p[data-state="' + state + '"]');
    return found ? found.textContent : "";
  }

  function say(state, again) {
    status.textContent = again ? line(state) + " " + line("again") : line(state);
  }

  function stop(state) {
    // Кнопок входу більше немає: стан, «Почати знову», фокус на рядку стану.
    finished = true;
    actions.hidden = true;
    say(state, false);
    restart.hidden = false;
    status.focus();
  }

  function offerCopy() {
    copy.hidden = false;
  }

  function hold(busy) {
    create.disabled = busy;
    existing.disabled = busy;
  }

  function failed(state) {
    failures += 1;
    say(state, failures >= 2);
    if (failures >= 2) {
      offerCopy();
    }
    hold(false);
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

  async function post(path, fields) {
    const answer = await fetch(path, {
      method: "POST",
      body: new URLSearchParams(fields),
      credentials: "same-origin",
    });
    if (!answer.ok) {
      throw new Error(path);
    }
    return answer.json();
  }

  copy.addEventListener("click", async function () {
    try {
      await navigator.clipboard.writeText(location.href);
      say("copied", false);
    } catch (error) {
      address.textContent = location.href;
      address.hidden = false;
      say("copy_failed", false);
    }
  });

  restart.addEventListener("click", function () {
    location.reload();
  });

  if (!window.PublicKeyCredential || !navigator.credentials) {
    say("unsupported", false);
    offerCopy();
    return;
  }

  async function capable() {
    if (typeof PublicKeyCredential.getClientCapabilities !== "function") {
      return true;
    }
    try {
      const caps = await PublicKeyCredential.getClientCapabilities();
      return !(caps.passkeyPlatformAuthenticator === false && caps.hybridTransport === false);
    } catch (error) {
      return true;
    }
  }

  async function prepare() {
    const flow = form.elements.flow.value;
    const [made, got, works] = await Promise.all([
      post("/passkey/new/options", { flow: flow }),
      post("/passkey/existing/options", { flow: flow }),
      capable(),
    ]);
    const createKey = Object.assign({}, made.options, {
      challenge: bytes(made.options.challenge),
      user: Object.assign({}, made.options.user, { id: bytes(made.options.user.id) }),
      excludeCredentials: [],
    });
    const getKey = Object.assign({}, got.options, {
      challenge: bytes(got.options.challenge),
      allowCredentials: [],
    });
    const longest = Math.max(made.options.timeout || 0, got.options.timeout || 0);
    return {
      create: { publicKey: createKey, ceremony: made.ceremony },
      get: { publicKey: getKey, ceremony: got.ceremony, rpId: got.options.rpId },
      works: works,
      longest: longest,
    };
  }

  function send(action, ceremony, credential) {
    form.elements.ceremony.value = ceremony;
    form.elements.credential.value = JSON.stringify(credential);
    form.action = action;
    finished = true;
    form.submit();
  }

  function ready(given) {
    if (!given.works) {
      say("unsupported", false);
      offerCopy();
      return;
    }
    const lifetime = Number(form.dataset.lifetime) * 1000;
    const left = lifetime - given.longest;
    if (left > 0) {
      window.setTimeout(function () {
        if (!finished) {
          stop("expired");
        }
      }, left);
    }
    actions.hidden = false;

    create.addEventListener("click", async function () {
      hold(true);
      let made;
      try {
        made = await navigator.credentials.create({ publicKey: given.create.publicKey });
      } catch (error) {
        failed("cancel_create");
        return;
      }
      if (!made) {
        failed("cancel_create");
        return;
      }
      const response = made.response;
      send("/passkey/new", given.create.ceremony, {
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
    });

    existing.addEventListener("click", async function () {
      hold(true);
      let made;
      try {
        made = await navigator.credentials.get({ publicKey: given.get.publicKey });
      } catch (error) {
        failed("cancel_get");
        return;
      }
      if (!made) {
        failed("cancel_get");
        return;
      }
      let known = true;
      try {
        const answer = await post("/passkey/existing/known", { flow: form.elements.flow.value, credential: made.id });
        known = answer.known !== false;
      } catch (error) {
        known = true; // сервер сам скаже на сторінці, якщо печатка минула
      }
      if (!known) {
        if (typeof PublicKeyCredential.signalUnknownCredential === "function") {
          PublicKeyCredential.signalUnknownCredential({ rpId: given.get.rpId, credentialId: made.id }).catch(
            function () {},
          );
        }
        failed("absence");
        return;
      }
      const response = made.response;
      send("/passkey/existing", given.get.ceremony, {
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
    });
  }

  prepare().then(ready, function () {
    stop("unready");
  });
})();
