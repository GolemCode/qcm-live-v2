"use strict";
// Téléphone : n'affiche que les propositions, jamais l'énoncé (AFF-01). Chaque choix part aussitôt.
(() => {
  const root = document.getElementById("phone");
  const status = document.getElementById("status");
  let current = null; // indice de la question affichée
  let chosen = new Set();
  let multiple = false;
  let none = null; // identifiant de « Aucune de ces réponses n'est correcte » (ETU-12)

  const show = (phase) => {
    for (const id of ["waiting", "running", "finished"]) {
      document.getElementById(id).hidden = id !== phase;
    }
    root.dataset.phase = phase;
  };
  const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s) % 60).padStart(2, "0")}`;

  function paint() {
    for (const button of document.querySelectorAll("#choices button")) {
      button.setAttribute("aria-pressed", String(chosen.has(Number(button.dataset.id))));
    }
  }

  async function send() {
    const question = current;
    status.textContent = "Envoi en cours…";
    try {
      const response = await fetch(root.dataset.answer, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": root.dataset.csrf },
        body: JSON.stringify({ question, choices: [...chosen] }),
      });
      const data = await response.json();
      if (question !== current) return;
      status.textContent = response.ok ? "Réponse enregistrée" : data.error;
    } catch {
      status.textContent = "Réponse non envoyée : vérifiez la connexion.";
    }
  }

  function choose(id) {
    if (multiple) {
      if (chosen.has(id)) chosen.delete(id); else chosen.add(id);
      // « Aucune… » exclut les autres cases, et inversement.
      if (chosen.has(id) && id === none) chosen = new Set([id]);
      else if (chosen.has(id)) chosen.delete(none);
    } else {
      chosen = new Set([id]);
    }
    paint();
    send();
  }

  function render(data) {
    show(data.phase);
    if (data.phase !== "running") return;
    document.getElementById("remaining").textContent = clock(data.remaining);
    document.body.dataset.color = data.color;
    if (data.question === current) return;
    current = data.question;
    multiple = data.multiple;
    none = data.choices.find((c) => c.none)?.id ?? null;
    chosen = new Set(data.answer);
    status.textContent = data.answer.length ? "Réponse enregistrée" : "";
    document.getElementById("shape").textContent = data.shape;
    document.getElementById("color").textContent = `Couleur ${data.color}`;
    const list = document.getElementById("choices");
    list.replaceChildren(...data.choices.map((c) => {
      const li = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.id = c.id;
      button.textContent = c.text;
      button.addEventListener("click", () => choose(c.id));
      li.append(button);
      return li;
    }));
    paint();
  }

  async function poll() {
    try {
      const response = await fetch(root.dataset.state, { cache: "no-store" });
      if (response.ok) render(await response.json());
    } catch {
      // réseau momentanément absent : on réessaie à la seconde suivante
    } finally {
      setTimeout(poll, 1000);
    }
  }
  poll();
})();
