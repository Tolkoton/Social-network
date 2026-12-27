// Сторінка коду для Muse (pages/muse.py; слова — англійською, з <p data-state>). Без сторонніх бібліотек.
//
// Кнопка «Copy» схована, доки скрипт не готовий; є navigator.clipboard — показуємо її. Натиск —
// clipboard.writeText(код з data-key): удалося — «Copied.» у #status; ні — «Couldn’t copy. Select the code and
// copy it.», код виділено (людина копіює сама), фокус на рядку стану. Без clipboard кнопки немає: код і так
// видно, і його можна виділити.
"use strict";

(function () {
  const key = document.getElementById("key");
  const copy = document.getElementById("copy");
  const status = document.getElementById("status");
  if (!key || !copy || !status || !navigator.clipboard) {
    return;
  }

  function say(state) {
    const found = document.querySelector('p[data-state="' + state + '"]');
    status.textContent = found ? found.textContent : "";
  }

  function select() {
    const range = document.createRange();
    range.selectNodeContents(key);
    const chosen = window.getSelection();
    if (chosen) {
      chosen.removeAllRanges();
      chosen.addRange(range);
    }
  }

  copy.hidden = false;
  copy.addEventListener("click", async function () {
    try {
      await navigator.clipboard.writeText(key.dataset.key || "");
      say("copied");
    } catch (error) {
      select();
      say("copy_failed");
      status.focus();
    }
  });
})();
