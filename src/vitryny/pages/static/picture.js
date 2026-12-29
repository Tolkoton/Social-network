// Форма «Add a picture» на сторінці картки (pages/view.py, картка 44; слова — з <p data-state>). Без бібліотек.
//
// До вибору — лише «Choose a picture» (label над input file); «Send» скрипт ховає. Після вибору — вибране фото,
// головна «Send» і «Choose another» (знову відкриває вибір): так людина не надішле випадково особисте фото.
// Порожній файл — «The file is empty.» одразу. «Send»: кнопка неактивна, «Sending…»; фото, більше за межу
// (data-max), скрипт зменшує (canvas → JPEG, кілька спроб); не вдалося — «File must be up to … MB.». Тоді
// fetch тієї самої форми (multipart, cookie сесії) і код підсумку з <main data-code> відповіді — його слово в
// #status; немає коду чи мережа впала — «Couldn’t send. Please try again.». Прийнято — сторінка
// перезавантажується, щоб показати малюнок. Без скрипту форма йде звичайно, і сервер сам пише слово в #status.
"use strict";

(function () {
  const form = document.getElementById("picture-form");
  const input = document.getElementById("picture");
  const send = document.getElementById("send");
  const another = document.getElementById("another");
  const anotherLine = document.getElementById("another-line");
  const preview = document.getElementById("preview");
  const chosen = document.getElementById("chosen");
  const status = document.getElementById("status");
  if (!form || !input || !send || !another || !anotherLine || !preview || !chosen || !status) {
    return;
  }
  const max = Number(form.dataset.max || "0");
  let shown = "";

  function say(state) {
    const found = document.querySelector('p[data-state="' + state + '"]');
    status.textContent = found ? found.textContent : "";
    const tone = found ? found.dataset.tone : "";
    if (tone) {
      status.dataset.tone = tone;
    } else {
      delete status.dataset.tone;
    }
    if (state !== "sending") {
      status.focus();
    }
  }

  function chosenFile() {
    return input.files && input.files.length ? input.files[0] : null;
  }

  function reset() {
    if (shown) {
      URL.revokeObjectURL(shown);
      shown = "";
    }
    preview.hidden = true;
    send.hidden = true;
    anotherLine.hidden = true;
  }

  async function shrink(file) {
    if (file.size <= max) {
      return file;
    }
    if (typeof createImageBitmap !== "function") {
      return null;
    }
    const bitmap = await createImageBitmap(file);
    let scale = Math.sqrt(max / file.size);
    for (let attempt = 0; attempt < 6; attempt += 1) {
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.floor(bitmap.width * scale));
      canvas.height = Math.max(1, Math.floor(bitmap.height * scale));
      const context = canvas.getContext("2d");
      if (!context) {
        return null;
      }
      context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      const blob = await new Promise(function (done) {
        canvas.toBlob(done, "image/jpeg", 0.85);
      });
      if (blob && blob.size > 0 && blob.size <= max) {
        return blob;
      }
      scale *= 0.8;
    }
    return null;
  }

  reset();
  input.addEventListener("change", function () {
    reset();
    status.textContent = "";
    delete status.dataset.tone;
    const file = chosenFile();
    if (!file) {
      return;
    }
    if (file.size === 0) {
      say("empty");
      return;
    }
    shown = URL.createObjectURL(file);
    chosen.src = shown;
    preview.hidden = false;
    send.hidden = false;
    anotherLine.hidden = false;
    send.focus();
  });

  another.addEventListener("click", function () {
    input.click();
  });

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    const file = chosenFile();
    if (!file) {
      input.click();
      return;
    }
    if (file.size === 0) {
      say("empty");
      return;
    }
    send.disabled = true;
    another.disabled = true;
    say("sending");
    try {
      let blob = null;
      try {
        blob = await shrink(file);
      } catch (error) {
        blob = null;
      }
      if (!blob) {
        say("size");
        return;
      }
      const body = new FormData();
      body.append("form", form.elements.namedItem("form").value);
      body.append("picture", blob, blob === file ? file.name : "picture.jpg");
      const response = await fetch(form.action, { method: "POST", body: body, credentials: "same-origin" });
      const text = await response.text();
      const page = new DOMParser().parseFromString(text, "text/html");
      const main = page.querySelector("main[data-code]");
      const code = main ? main.dataset.code : "";
      if (code === "accepted") {
        say("accepted");
        window.setTimeout(function () {
          window.location.reload();
        }, 1500);
        return;
      }
      if (code === "token") {
        window.location.reload();
        return;
      }
      say(document.querySelector('p[data-state="' + code + '"]') ? code : "fault");
    } catch (error) {
      say("fault");
    } finally {
      send.disabled = false;
      another.disabled = false;
    }
  });
})();
