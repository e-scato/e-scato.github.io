// e-schato — page d'un texte : bascule normalisé / diplomatique, fac-similé synchronisé.
(function () {
  const edition = document.getElementById("edition");
  const lecture = document.querySelector(".lecture");
  const pages = JSON.parse(document.getElementById("pages").textContent || "[]");
  const img = document.getElementById("fac-img");
  const lien = document.getElementById("fac-lien");
  const numero = document.getElementById("fac-n");
  const prec = document.getElementById("fac-prec");
  const suiv = document.getElementById("fac-suiv");
  const memo = (k, v) => { try { if (v === undefined) return localStorage.getItem("eschato-" + k); localStorage.setItem("eschato-" + k, v); } catch (e) { return null; } };

  // --- forme du texte
  let mode = memo("mode") || "reg";
  const boutons = document.querySelectorAll(".bascule button");
  function choisirMode(m) {
    mode = m;
    edition.classList.toggle("mode-reg", m === "reg");
    edition.classList.toggle("mode-orig", m === "orig");
    boutons.forEach(b => b.setAttribute("aria-pressed", String(b.dataset.mode === m)));
    memo("mode", m);
    suivre();
  }
  boutons.forEach(b => b.addEventListener("click", () => choisirMode(b.dataset.mode)));

  // --- normalisations incertaines
  const incertain = document.getElementById("incertain");
  incertain.checked = memo("incertain") === "1";
  const signaler = () => { edition.classList.toggle("signaler", incertain.checked); memo("incertain", incertain.checked ? "1" : "0"); };
  incertain.addEventListener("change", signaler);

  // --- fac-similé
  const voirFac = document.getElementById("voir-fac");
  const etroit = window.matchMedia("(max-width: 900px)").matches;
  voirFac.checked = pages.length > 0 && (memo("fac") ?? (etroit ? "0" : "1")) === "1";
  voirFac.disabled = pages.length === 0;
  const montrerFac = () => { lecture.classList.toggle("sans-fac", !voirFac.checked); memo("fac", voirFac.checked ? "1" : "0"); };
  voirFac.addEventListener("change", () => { montrerFac(); suivre(); });

  img.addEventListener("load", () => img.classList.remove("charge"));
  img.addEventListener("error", () => img.classList.remove("charge"));
  let courante = -1;
  function afficher(i) {
    if (!pages.length) return;
    i = Math.max(0, Math.min(pages.length - 1, i));
    if (i === courante) return;
    courante = i;
    const p = pages[i];
    img.classList.add("charge");
    img.src = p.img;
    lien.href = p.grande;
    numero.textContent = `page ${p.n} · ${i + 1} / ${pages.length}`;
    prec.disabled = i === 0;
    suiv.disabled = i === pages.length - 1;
    document.querySelectorAll(".pb.actif").forEach(e => e.classList.remove("actif"));
    marques().filter(e => e.dataset.n === p.n).forEach(e => e.classList.add("actif"));
    const suivante = pages[i + 1];
    if (suivante) { const pre = new Image(); pre.src = suivante.img; }
  }
  const indexDe = n => pages.findIndex(p => p.n === n);
  const marques = () => Array.from(edition.querySelectorAll(mode === "reg" ? ".pb-bloc, .pb-norm" : ".pb-bloc, .pb-orig"));

  // page affichée = dernier saut de page passé au-dessus du tiers haut de l'écran
  let manuel = false, attente = false;
  function suivre() {
    if (manuel || !voirFac.checked) return;
    const seuil = window.innerHeight * 0.33;
    let n = null;
    for (const m of marques()) {
      if (m.getBoundingClientRect().top <= seuil) n = m.dataset.n; else break;
    }
    afficher(n === null ? 0 : Math.max(0, indexDe(n)));
  }
  window.addEventListener("scroll", () => {
    manuel = false;
    if (attente) return;
    attente = true;
    requestAnimationFrame(() => { attente = false; suivre(); });
  }, { passive: true });

  edition.addEventListener("click", e => {
    const pb = e.target.closest(".pb");
    if (!pb) return;
    if (!voirFac.checked) { voirFac.checked = true; montrerFac(); }
    manuel = true;
    afficher(indexDe(pb.dataset.n));
  });
  prec.addEventListener("click", () => { manuel = true; afficher(courante - 1); });
  suiv.addEventListener("click", () => { manuel = true; afficher(courante + 1); });

  // --- arrivée depuis la recherche : …/<id>.html?vue=orig#<xml:id du segment>
  const vue = new URL(window.location).searchParams.get("vue");
  if (vue === "reg" || vue === "orig") mode = vue;
  choisirMode(mode);
  signaler();
  montrerFac();
  afficher(0);
  const cible = window.location.hash ? document.getElementById(decodeURIComponent(window.location.hash.slice(1))) : null;
  if (cible) {
    cible.classList.add("trouve");
    // après le saut du navigateur vers l'ancre (qui place la phrase en haut, sous la barre d'outils)
    if ("scrollRestoration" in history) history.scrollRestoration = "manual";
    const centrer = () => cible.scrollIntoView({ block: "center" });
    centrer();
    window.addEventListener("load", () => setTimeout(centrer, 50));
  }
  suivre();
})();
