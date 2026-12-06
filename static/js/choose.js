"use strict";
// Filtre la liste des noms pendant la saisie, sans tenir compte des majuscules ni des accents.
(() => {
  const fold = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const input = document.getElementById("search");
  for (const el of document.querySelectorAll(".search")) el.hidden = false;
  input.addEventListener("input", () => {
    const wanted = fold(input.value.trim());
    for (const li of document.querySelectorAll("#students li")) {
      li.hidden = !fold(li.dataset.name).includes(wanted);
    }
  });
})();
