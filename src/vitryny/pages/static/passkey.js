// Сторінка входу (pages/login.py; слова — англійською, з <p data-state>). Без сторонніх бібліотек; байти WebAuthn ходять base64url.
// Основа шляхів — data-base форми: /passkey для входу OAuth, /connect для коду Muse (pages/muse.py); нижче —
// шляхи для /passkey, для /connect вони ті самі з іншою основою.
//
// Крок 0, завантаження. Немає PublicKeyCredential — стан «Passkeys don’t work here» і «Copy address».
//   Інакше в рядку стану «Getting ready…» і одразу беремо параметри обох видів: POST /passkey/new/options і
//   POST /passkey/existing/options (форма з flow). Не вийшло — «Couldn’t get sign-in ready» і «Start again».
//   getClientCapabilities (де є) — лише щоб сказати «тут не працює», коли браузер прямо каже, що немає ні ключів
//   пристрою, ні телефона поруч. Далі рядок стану чистимо, показуємо #actions і заводимо таймер: data-lifetime
//   форми мінус найбільший timeout параметрів — щоб печатка не минула посеред дотику. Час вийшов — кнопки
//   ховаються, «Time’s up…» і «Start again».
// Крок 1, «Create a passkey»: navigator.credentials.create — перший await у кліку (Safari відкриває Face ID
//   лише в жесті людини), без uiMode і mediation. Відповідь — у credential, форма на POST /passkey/new.
// Крок 2, «Sign in with a passkey»: navigator.credentials.get з порожнім allowCredentials — так само першим await.
//   У catch обох кроків дивимося на error.name: NotSupportedError чи SecurityError — браузер тут ключів не вміє,
//   тож кнопки ховаються, «Passkeys don’t work here…» і «Copy address» (unsupported); решта — скасовано.
// Крок 3: перед відправкою — POST /passkey/existing/known (flow і id ключа). «Ні» — signalUnknownCredential (де є),
//   щоб телефон прибрав ключ, і стан «This passkey no longer works. You can create a new one.» 400 — печатка
//   застаріла: «Time’s up…» і «Start again». Інша помилка (мережа) — шлемо форму, сервер сам скаже.
// Крок 4: форма на POST /passkey/existing; сервер повертає людину в програму (303) або сторінку «Sign-in failed».
// Крок 5, невдачі: скасовано — свій рядок для створення й для входу; дві невдачі поспіль — дописуємо «Still not
//   working? Tap “Copy address”…» і показуємо «Copy address». Копіювання не вдалося — адреса текстом. Після
//   невдачі фокус переходить на рядок стану (GOV.UK error summary, WCAG 2.4.3, 3.3.1): людина бачить, що сталося.
//   Невдача, що прийшла, коли час уже вийшов (вікно ключа лишалося відкритим), — «Time’s up…», не «Passkey not
//   created».
// Стани — у #status (role=status): textContent рядка <p data-state>; невдачі (cancel_*, absence, unsupported,
// expired, unready) — з data-tone="bad" (червона рамка, page.css), copied, copy_failed, preparing — без нього.
// Під час запиту кнопки неактивні. «Start again» — location.reload(): нова сторінка, нова печатка.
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
  const base = form.dataset.base || "/passkey";
  let failures = 0;
  let finished = false;

  function line(state) {
    const found = document.querySelector('p[data-state="' + state + '"]');
    return found ? found.textContent : "";
  }

  function say(state, again, tone) {
    status.textContent = again ? line(state) + " " + line("again") : line(state);
    if (tone) {
      status.dataset.tone = tone;
    } else {
      delete status.dataset.tone;
    }
  }

  function quiet() {
    status.textContent = "";
    delete status.dataset.tone;
  }

  function stop(state) {
    // Кнопок входу більше немає: стан, «Start again», фокус на рядку стану.
    finished = true;
    actions.hidden = true;
    say(state, false, "bad");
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
    if (finished) {
      // Час вийшов, поки було відкрите вікно ключа: кнопок уже немає.
      stop("expired");
      return;
    }
    failures += 1;
    say(state, failures >= 2, "bad");
    if (failures >= 2) {
      offerCopy();
    }
    hold(false);
    status.focus();
  }

  function unsupported() {
    // Браузер прямо каже, що ключів тут не буде: кнопок входу більше немає, лише «Copy address».
    finished = true;
    actions.hidden = true;
    say("unsupported", false, "bad");
    offerCopy();
    status.focus();
  }

  function refused(error) {
    return error && (error.name === "NotSupportedError" || error.name === "SecurityError");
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
      const error = new Error(path);
      error.status = answer.status;
      throw error;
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
    say("unsupported", false, "bad");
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
    say("preparing", false);
    const flow = form.elements.flow.value;
    const [made, got, works] = await Promise.all([
      post(base + "/new/options", { flow: flow }),
      post(base + "/existing/options", { flow: flow }),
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
    quiet();
    if (!given.works) {
      say("unsupported", false, "bad");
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
        if (refused(error) && !finished) {
          unsupported();
          return;
        }
        failed("cancel_create");
        return;
      }
      if (!made) {
        failed("cancel_create");
        return;
      }
      const response = made.response;
      send(base + "/new", given.create.ceremony, {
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
        if (refused(error) && !finished) {
          unsupported();
          return;
        }
        failed("cancel_get");
        return;
      }
      if (!made) {
        failed("cancel_get");
        return;
      }
      let known = true;
      try {
        const answer = await post(base + "/existing/known", { flow: form.elements.flow.value, credential: made.id });
        known = answer.known !== false;
      } catch (error) {
        if (error.status === 400) {
          stop("expired"); // печатка застаріла
          return;
        }
        known = true; // мережа: сервер сам скаже на сторінці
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
      send(base + "/existing", given.get.ceremony, {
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
