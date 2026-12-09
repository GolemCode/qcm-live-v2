"use strict";
// Tableau projeté : n'affiche que les énoncés (AFF-01). Interroge le serveur chaque seconde.
(() => {
  const root = document.getElementById("board");
  const band = document.getElementById("band");
  const show = (phase) => {
    for (const id of ["waiting", "running", "finished"]) {
      document.getElementById(id).hidden = id !== phase;
    }
    root.dataset.phase = phase;
  };
  const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s) % 60).padStart(2, "0")}`;

  function render(data) {
    show(data.phase);
    if (data.phase === "waiting") {
      document.getElementById("count").textContent = `${data.connected.length} / ${data.total}`;
      const list = document.getElementById("connected");
      list.replaceChildren(...data.connected.map((name) => {
        const li = document.createElement("li");
        li.textContent = name;
        return li;
      }));
    } else if (data.phase === "running") {
      const range = data.first === data.last ? `Question ${data.first}` : `Questions ${data.first}–${data.last}`;
      band.textContent = `${range} sur ${data.count} · ${clock(data.remaining)} · ${data.answered} / ${data.present} ont répondu`;
      const list = document.getElementById("questions");
      list.replaceChildren(...data.questions.map((q) => {
        const li = document.createElement("li");
        li.className = `color-${q.color}`;
        const number = document.createElement("span");
        number.className = "number";
        number.textContent = q.color;
        const shape = document.createElement("span");
        shape.className = "shape";
        shape.textContent = q.shape;
        const text = document.createElement("p");
        text.className = "statement";
        text.textContent = q.text;
        li.append(shape, " ", number, text);
        if (q.multiple) {
          const note = document.createElement("p");
          note.className = "note";
          note.textContent = "Plusieurs réponses possibles";
          li.append(note);
        }
        return li;
      }));
    } else {
      band.textContent = "";
    }
  }

  async function poll() {
    try {
      const response = await fetch(root.dataset.state, { cache: "no-store" });
      if (response.ok) render(await response.json());
    } finally {
      setTimeout(poll, 1000);
    }
  }
  poll();
})();
