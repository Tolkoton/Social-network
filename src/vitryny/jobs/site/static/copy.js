// Кнопки «Copy» на /join відкритого сайту (jobs/site/about.py; картка 77). Без сторонніх бібліотек.
//
// Кожна button[data-copy] копіює значення поля input#<data-copy> (readonly): navigator.clipboard.writeText, тоді
// текст кнопки — data-done («Copied»), фокус лишається на кнопці. Немає clipboard чи запис відмовив — поле
// виділено, людина копіює сама. Без скрипту кнопок не видно (атрибут hidden), а поле все одно виділяється.
"use strict";

(function () {
  document.querySelectorAll("button[data-copy]").forEach(function (button) {
    const field = document.getElementById(button.dataset.copy);
    if (!field) {
      return;
    }
    const label = button.textContent;
    button.hidden = false;
    field.addEventListener("focus", function () {
      field.select();
    });
    button.addEventListener("click", function () {
      function chosen() {
        field.focus();
        field.select();
      }
      if (!navigator.clipboard || !navigator.clipboard.writeText) {
        chosen();
        return;
      }
      navigator.clipboard.writeText(field.value).then(
        function () {
          button.textContent = button.dataset.done || label;
        },
        chosen
      );
    });
  });
})();
