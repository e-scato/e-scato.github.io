// e-schato — recherche dans tous les textes (index : recherche-index.js, écrit par construire.py).
(function () {
  const INDEX = window.INDEX_RECHERCHE || { livres: [], segs: [] };
  const champ = document.getElementById("q");
  const bilan = document.getElementById("bilan");
  const zone = document.getElementById("resultats");
  const MAX = 300;  // phrases affichées au plus

  // Même forme que plier() dans construire.py : minuscules, sans accents, ſ = s, u = v, i = j.
  const EQUIV = { "ſ": "s", "v": "u", "j": "i", "æ": "ae", "œ": "oe" };
  function plierCar(c) {
    c = c.toLowerCase();
    c = EQUIV[c] || c;
    return c.normalize("NFD").replace(/\p{M}/gu, "");
  }
  function plier(s) { let o = ""; for (const c of s) o += plierCar(c); return o; }
  // forme pliée + position, dans le texte d'origine, de chaque caractère plié (pour surligner)
  function plierAvecCarte(s) {
    let o = "", carte = [], i = 0;
    for (const c of s) {
      const p = plierCar(c);
      for (let k = 0; k < p.length; k++) carte.push(i);
      o += p;
      i += c.length;
    }
    carte.push(i);
    return { o, carte };
  }

  const segs = INDEX.segs.map(([livre, id, reg, orig]) => ({ livre, id, reg, orig, pReg: plier(reg), pOrig: plier(orig) }));

  const esc = s => s.replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  // « expression exacte » ou "expression" : un seul terme ; sinon chaque mot est un terme
  function termes(q) {
    const t = [];
    q = q.replace(/[«"“]\s*([^»"”]+?)\s*[»"”]/g, (_, e) => { t.push(plier(e)); return " "; });
    for (const m of q.split(/\s+/)) if (m.trim()) t.push(plier(m.trim()));
    return t.filter(x => x.length > 0);
  }

  function surligner(texte, ts) {
    const { o, carte } = plierAvecCarte(texte);
    const zones = [];
    for (const t of ts) {
      let k = o.indexOf(t);
      while (k >= 0) { zones.push([carte[k], carte[k + t.length]]); k = o.indexOf(t, k + t.length); }
    }
    zones.sort((a, b) => a[0] - b[0]);
    let h = "", pos = 0;
    for (const [a, b] of zones) {
      if (a < pos) continue;
      h += esc(texte.slice(pos, a)) + "<mark>" + esc(texte.slice(a, b)) + "</mark>";
      pos = b;
    }
    return h + esc(texte.slice(pos));
  }

  function chercher() {
    const q = champ.value.trim();
    const url = new URL(window.location);
    if (q) url.searchParams.set("q", q); else url.searchParams.delete("q");
    history.replaceState(null, "", url);
    zone.innerHTML = "";
    const ts = termes(q);
    if (!ts.length) { bilan.textContent = ""; return; }
    const trouves = [];
    for (const s of segs) {
      const dansReg = ts.every(t => s.pReg.includes(t));
      const dansOrig = ts.every(t => s.pOrig.includes(t));
      if (dansReg || dansOrig) trouves.push({ s, vue: dansReg ? "reg" : "orig" });
    }
    const livres = new Set(trouves.map(r => r.s.livre));
    bilan.textContent = trouves.length
      ? `${trouves.length} phrase${trouves.length > 1 ? "s" : ""} dans ${livres.size} texte${livres.size > 1 ? "s" : ""}`
        + (trouves.length > MAX ? ` (les ${MAX} premières affichées)` : "")
      : "Aucune phrase trouvée.";
    let html = "", courant = -1;
    for (const { s, vue } of trouves.slice(0, MAX)) {
      const l = INDEX.livres[s.livre];
      if (s.livre !== courant) {
        if (courant >= 0) html += "</ol></section>";
        courant = s.livre;
        const n = trouves.filter(r => r.s.livre === s.livre).length;
        html += `<section class="res-livre"><h2><a href="${esc(l.corpus)}/${esc(l.id)}.html">${esc(l.titre)}</a>`
          + `${l.annee ? ` <span class="res-annee">${esc(String(l.annee))}</span>` : ""}`
          + ` <span class="res-n">${n}</span></h2><ol>`;
      }
      const lien = `${esc(l.corpus)}/${esc(l.id)}.html?vue=${vue}#${encodeURIComponent(s.id)}`;
      const autre = vue === "reg" ? s.orig : s.reg;
      html += `<li><a href="${lien}">${surligner(vue === "reg" ? s.reg : s.orig, ts)}</a>`
        + `<span class="res-autre">${vue === "reg" ? "diplomatique" : "normalisé"} : ${surligner(autre, ts)}</span></li>`;
    }
    if (courant >= 0) html += "</ol></section>";
    zone.innerHTML = html;
  }

  let minuterie;
  champ.addEventListener("input", () => { clearTimeout(minuterie); minuterie = setTimeout(chercher, 200); });
  const q0 = new URL(window.location).searchParams.get("q");
  if (q0) { champ.value = q0; chercher(); }
})();
