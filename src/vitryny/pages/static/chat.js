// Чат (pages/chat.py, картка 53; слова — англійською, з <p data-state>). Без сторонніх бібліотек; байти WebAuthn
// ходять base64url.
//
// «Send»: скрипт шле форму сам (fetch, та сама адреса й поля), кнопка неактивна, поки йде запит; текст у полі
//   лишається. Відповідь — сторінка: 303 на чат (збережено) — сторінка чату відкривається наново; <main
//   data-code="length|rejection"> — рядок над полем (#status, рамка червона), фокус на рядку; data-code="token"
//   (вхід минув) — «Time’s up. Sign in again.» і кнопка «Sign in with a passkey» тут же, у чаті; інший код
//   (ownership, state, absence, fault) — сторінка відповіді замість чату. Мережа не відповіла — форма йде звичайно.
// Вхід у чаті: параметри входу скрипт бере зі сторінки GET /signin?next=ЦЕЙ_ЧАТ одразу, як вхід минув (до кліку:
//   navigator.credentials.get — перший await у кліку, Safari відкриває Face ID лише в жесті людини). Клік —
//   credentials.get, POST /signin; сервер повертає на чат (303) — скрипт бере з нової сторінки свіжу печатку форми
//   і надсилає той самий текст (WCAG 2.2.5). Скасовано чи вхід не вдався — «You weren’t signed in…», нові параметри
//   — з відповіді. Немає PublicKeyCredential — «Sign-in doesn’t work here…».
"use strict";

(function () {
  const form = document.getElementById("chat-form");
  const status = document.getElementById("status");
  const send = document.getElementById("send");
  const again = document.getElementById("again");
  const signin = document.getElementById("signin");
  if (!form || !status || !send || !again || !signin || !window.fetch || !window.DOMParser) {
    return;
  }
  const chatPath = new URL(form.action, location.href).pathname;
  let ceremony = null;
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

  async function fetchPage(url, body) {
    const options = { credentials: "same-origin", redirect: "follow" };
    if (body) {
      options.method = "POST";
      options.body = body;
    }
    const response = await fetch(url, options);
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    const main = page.querySelector("main");
    return { response: response, page: page, code: main ? main.dataset.code : undefined };
  }

  function show(page) {
    document.replaceChild(document.importNode(page.documentElement, true), document.documentElement);
  }

  function remember(page) {
    const found = page.getElementById("signin-form");
    const sealed = page.querySelector('#signin-form input[name="ceremony"]');
    ceremony = found && sealed ? { form: found.dataset, sealed: sealed.value } : null;
  }

  async function prepare() {
    try {
      remember((await fetchPage("/signin?next=" + encodeURIComponent(chatPath))).page);
    } catch (error) {
      ceremony = null;
    }
  }

  async function deliver() {
    busy = true;
    send.disabled = true;
    let answer;
    try {
      answer = await fetchPage(form.action, new URLSearchParams(new FormData(form)));
    } catch (error) {
      form.submit();
      return;
    }
    busy = false;
    send.disabled = false;
    const opened = new URL(answer.response.url).pathname === chatPath;
    if (answer.response.ok && opened && answer.code === undefined) {
      location.assign(chatPath);
      return;
    }
    if (answer.code === "length" || answer.code === "rejection") {
      say(answer.code);
      return;
    }
    if (answer.code === "token") {
      if (!window.PublicKeyCredential || !navigator.credentials) {
        say("unsupported");
        return;
      }
      remember(answer.page);
      if (!ceremony) {
        await prepare();
      }
      again.hidden = false;
      say("expired");
      return;
    }
    show(answer.page);
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    if (!busy) {
      deliver();
    }
  });

  signin.addEventListener("click", async function () {
    if (busy) {
      return;
    }
    if (!ceremony) {
      say("cancel");
      await prepare();
      return;
    }
    busy = true;
    signin.disabled = true;
    const data = ceremony.form;
    let made;
    try {
      made = await navigator.credentials.get({
        publicKey: {
          challenge: bytes(data.challenge),
          rpId: data.rpId,
          timeout: Number(data.timeout) || undefined,
          allowCredentials: [],
          userVerification: "required",
        },
      });
    } catch (error) {
      made = null;
    }
    if (!made) {
      busy = false;
      signin.disabled = false;
      say("cancel");
      return;
    }
    const response = made.response;
    const credential = JSON.stringify({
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
    let entered;
    try {
      entered = await fetchPage("/signin", new URLSearchParams({ ceremony: ceremony.sealed, credential: credential }));
    } catch (error) {
      entered = null;
    }
    busy = false;
    signin.disabled = false;
    const fresh = entered ? entered.page.querySelector('#chat-form input[name="form"]') : null;
    if (!entered || entered.code !== undefined || !fresh) {
      if (entered) {
        remember(entered.page);
      }
      say("cancel");
      return;
    }
    form.elements.form.value = fresh.value;
    again.hidden = true;
    status.textContent = "";
    delete status.dataset.tone;
    deliver();
  });
})();
