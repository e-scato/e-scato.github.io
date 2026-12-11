"""Construit le site e-schato (HTML statique) à partir des TEI des corpus.

    python construire.py                                   # corpus par défaut (voir CORPUS)
    python construire.py --corpus libelles=../corpus-libelles/tei --sortie _site

Chaque corpus est un dossier de TEI (*.xml, ou <id>/<id>.tei.xml). Le site produit :
    index.html                 accueil
    methode.html               chaîne de traitement
    recherche.html             recherche dans tous les textes (index : static/recherche-index.js)
    <corpus>/index.html        catalogue
    <corpus>/<id>.html         édition : texte normalisé ou diplomatique, fac-similé IIIF
    <corpus>/tei/<id>.xml      TEI à télécharger
Tous les liens sont relatifs : le site marche aussi bien sur GitHub Pages qu'ouvert en local.
Dépendance : lxml.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from pathlib import Path

from lxml import etree

ICI = Path(__file__).resolve().parent
TEI = "{http://www.tei-c.org/ns/1.0}"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
NS = {"t": TEI[1:-1]}

# Corpus connus : dossier de TEI par défaut (dépôt voisin), titre, présentation.
CORPUS = {
    "libelles": {
        "dossier": ICI.parent / "corpus-libelles" / "tei",
        "titre": "Libelles",
        "presentation": "Pièces d'actualité imprimées pendant les guerres de Religion : déclarations, "
                        "arrêts, lettres, discours et pamphlets.",
    },
    "sermons": {
        "dossier": ICI.parent / "corpus-sermons" / "tei",
        "titre": "Sermons catholiques",
        "presentation": "Sermons de prédicateurs catholiques, en français et en latin, imprimés en France "
                        "entre 1562 et 1595.",
    },
}
# Prototype : tant que le dépôt du corpus est vide, on prend les TEI du dossier de travail.
PROTOTYPE = {"libelles": ICI.parent / "travail" / "output"}

FAC_TAILLE = "!1000,1400"  # taille des images IIIF affichées à côté du texte


def esc(s) -> str:
    return html.escape(str(s or ""), quote=True)


def espace(s: str | None) -> str:
    return re.sub(r"\s+", " ", s or "")


def local(el) -> str:
    return etree.QName(el).localname if isinstance(el.tag, str) else ""


def iiif(url: str, taille: str) -> str:
    """URL d'image IIIF (v2 ou v3) à une autre taille."""
    return re.sub(r"/full/(max|full)/0/default\.jpg$", f"/full/{taille}/0/default.jpg", url or "")


# --------------------------------------------------------------------------- lecture des TEI
def trouver_tei(dossier: Path) -> list[Path]:
    return sorted(set(dossier.glob("*.xml")) | set(dossier.glob("*/*.tei.xml")))


def metadonnees(root, chemin: Path) -> dict:
    def txt(xpath):
        el = root.find(xpath, NS)
        return espace(el.text).strip() if el is not None and el.text else ""

    bibl = ".//t:sourceDesc/t:bibl"
    date = root.find(f"{bibl}/t:date", NS)
    ref = root.find(f"{bibl}/t:ref", NS)  # la numérisation utilisée (pas celle de secours)
    regs = root.findall(".//t:reg", NS)
    pages = root.findall(".//t:body//t:pb", NS)
    # identifiant public (ustc-NNNN, eschato-NNNN) ; dans les TEI de travail du prototype, celui de la numérisation
    ident = (txt(".//t:publicationStmt/t:idno[@type='e-schato']") or txt(".//t:publicationStmt/t:idno[@type='local']")
             or chemin.name.split(".")[0])
    # dates de publication dans le corpus (revisionDesc, écrit par publier.py) : première, et dernière reprise
    changes = [(c.get("when") or "", espace("".join(c.itertext())).strip()) for c in root.iterfind(".//t:revisionDesc/t:change", NS)]
    publie = next((w for w, t in changes if t.startswith("Publication")), "")
    repris = [w for w, t in changes if t.startswith("Republication") and w > publie]
    return {
        "id": ident,
        "publie_le": publie,
        "maj_le": repris[-1] if repris else "",
        "titre": txt(f"{bibl}/t:title") or txt(".//t:titleStmt/t:title") or ident,
        "annee": (date.get("when") if date is not None else "") or "",
        "ustc": txt(f"{bibl}/t:idno[@type='USTC']"),
        "source": txt(f"{bibl}/t:distributor"),
        "numerisation": ref.get("target") if ref is not None else "",
        "pages": len(pages),
        "segments": len(regs),
        "norm_relue": any(r.get(XML_ID) == "relecture-norm" for r in root.iterfind(".//t:respStmt", NS)),
        "regs_relus": sum(1 for r in regs if r.get("resp") == "#relecture-norm"),
    }


# --------------------------------------------------------------------------- TEI -> HTML
FW = {"runningTitle": "titre courant", "quiremarks": "signature ou réclame", "numbering": "foliotation"}
BLOCS = {"p": "p", "head": "h2", "ab": "div", "signed": "p", "l": "div"}
CLASSES = {"head": "head", "ab": "ab", "signed": "signe", "l": "l"}


class Rendu:
    """Transforme le <body> d'une TEI en HTML ; garde la liste des pages pour le fac-similé."""

    def __init__(self):
        self.pages: list[dict] = []
        self.debut_bloc = True  # pour ne pas commencer un bloc par un saut de ligne

    def texte(self, s: str | None) -> str:
        s = espace(s)
        if s.strip():
            self.debut_bloc = False
        return esc(s)

    def page(self, pb, classe: str) -> str:
        n = pb.get("n") or str(len(self.pages) + 1)
        if classe != "pb-norm":
            self.pages.append({"n": n, "img": iiif(pb.get("facs"), FAC_TAILLE), "grande": pb.get("facs") or ""})
        return f'<span class="pb {classe}" data-n="{esc(n)}" title="Afficher la page {esc(n)}">p.&nbsp;{esc(n)}</span>'

    def enfants(self, el, mode: str) -> str:
        out = [self.texte(el.text)]
        for c in el:
            out.append(self.noeud(c, mode))
            out.append(self.texte(c.tail))
        return "".join(out)

    def noeud(self, el, mode: str = "") -> str:
        n = local(el)
        if not n:  # commentaire, instruction
            return ""
        if n == "lb":
            if mode == "reg":
                return " "
            if self.debut_bloc:
                return ""
            return '<br class="lb">'
        if n == "pb":
            return self.page(el, "pb-orig" if mode == "orig" else "pb-bloc")
        if n == "milestone":
            return ""
        if n == "fw":  # titres courants, signatures, réclames : visibles en diplomatique seulement
            if el.get("type") == "digitisation-artefact" or mode == "reg":
                return ""
            texte = espace("".join(el.itertext())).strip()
            return f'<span class="fw" title="{esc(FW.get(el.get("type"), "mise en page"))}">{esc(texte)}</span>' if texte else ""
        if n == "seg":
            return self.segment(el)
        if n == "hi":
            cl = "lettrine" if el.get("rend") == "drop-capital" else "hi"
            return f'<span class="{cl}">{self.enfants(el, mode)}</span>'
        if n == "figure":
            return '<span class="figure diplo" title="Ornement ou illustration">❦</span>'
        if n == "note":
            # note manuscrite (ajout d'un possesseur) : vue diplomatique seulement ; note imprimée : partout
            lab, cl = ("note manuscrite", "note diplo") if el.get("type") == "handwritten" else ("note", "note")
            return f'<span class="{cl}"><span class="note-lab">[{lab} :</span> {self.enfants(el, mode)}<span class="note-lab">]</span></span>'
        if n == "stamp":  # tampon de bibliothèque, cachet : ajout extérieur au texte, jamais affiché
            return ""
        if n == "div":
            cl = "page-titre" if el.get("type") == "titlePage" else "div"
            return f'<section class="{cl}">{self.enfants(el, mode)}</section>'
        if n == "lg":
            return f'<div class="lg">{self.enfants(el, mode)}</div>'
        if n in BLOCS:
            self.debut_bloc = True
            tag = BLOCS[n]
            cl = CLASSES.get(n)
            if el.get("rend") == "styled":  # MainZone-PStyled : paragraphe composé autrement (italique)
                cl = f"{cl} styled" if cl else "styled"
            corps = self.enfants(el, mode)
            self.debut_bloc = True
            return f'<{tag}{f" class={chr(34)}{cl}{chr(34)}" if cl else ""}>{corps}</{tag}>'
        if n in ("orig", "reg", "choice"):
            return self.enfants(el, mode)
        return self.enfants(el, mode)  # élément inconnu : on garde son texte

    def segment(self, seg) -> str:
        orig, reg = seg.find(f"{TEI}orig"), seg.find(f"{TEI}reg")
        sid = seg.get(XML_ID) or ""
        if orig is None or reg is None:
            return f'<span class="seg">{self.enfants(seg, "")}</span>'
        # en mode normalisé, les sauts de page tombés au milieu d'un segment sont placés devant lui
        # un saut de page en fin de segment (rien n'est imprimé après lui dans le segment, hors titre courant)
        # se place après le segment ; sinon devant
        def suite(pb):
            texte = pb.tail or ""
            for el in pb.itersiblings():
                if el.tag != f"{TEI}fw":
                    texte += "".join(el.itertext())
                texte += el.tail or ""
            return texte.strip()
        pbs = list(orig.iter(f"{TEI}pb"))
        avant = "".join(self.page(pb, "pb-norm") for pb in pbs if suite(pb))
        apres = "".join(self.page(pb, "pb-norm") for pb in pbs if not suite(pb))
        debut = self.debut_bloc
        h_orig = self.enfants(orig, "orig")
        self.debut_bloc = debut
        h_reg = self.enfants(reg, "reg").strip()
        if reg.get("resp"):
            statut, info = "relu", "normalisation relue"
        elif reg.get("cert") == "low":
            statut, info = "incertain", "normalisation automatique incertaine"
        else:
            statut, info = "auto", "normalisation automatique"
        diplo = espace("".join(orig.itertext())).strip()
        return (f'{avant}<span class="seg" id="{esc(sid)}">'
                f'<span class="orig">{h_orig}</span>'
                f'<span class="reg {statut}" title="{esc(diplo)} ({info})">{h_reg}</span></span>{apres}')

    def corps(self, root) -> str:
        body = root.find(".//t:body", NS)
        return self.enfants(body, "") if body is not None else ""


# --------------------------------------------------------------------------- recherche
HORS_PHRASE = {"fw", "stamp", "note", "figure", "milestone"}  # titres courants, tampons… : pas dans la phrase


def texte_de(el) -> str:
    """Texte d'un <orig> ou <reg>, sans ce qui est posé au milieu de la phrase (titre courant, tampon)."""
    morceaux = [el.text or ""]
    for c in el:
        if local(c) not in HORS_PHRASE:
            morceaux.append(texte_de(c))
        morceaux.append(" " if local(c) in ("lb", "pb") else "")
        morceaux.append(c.tail or "")
    return "".join(morceaux)


def phrases(root) -> list[tuple[str, str, str]]:
    """(xml:id, texte normalisé, texte diplomatique) de chaque segment, pour l'index de recherche.
    Diplomatique : césures recollées (« fortifie¬ roit » → « fortifieroit »), pour qu'on puisse chercher le mot."""
    out = []
    for seg in root.iter(f"{TEI}seg"):
        orig, reg = seg.find(f"{TEI}orig"), seg.find(f"{TEI}reg")
        if orig is None or not seg.get(XML_ID):
            continue
        o = re.sub(r"[¬-]\s+", "", texte_de(orig))
        r = texte_de(reg) if reg is not None else o
        out.append((seg.get(XML_ID), espace(r).strip(), espace(o).strip()))
    return out


def plier(s: str) -> str:
    """Forme de recherche, identique à plier() de static/recherche.js : minuscules, sans accents,
    ſ = s, u = v, i = j, æ = ae, œ = oe. « Roy », « ROI » et « roy » se retrouvent."""
    import unicodedata
    out = []
    for c in s.lower():
        c = {"ſ": "s", "v": "u", "j": "i", "æ": "ae", "œ": "oe", "ẽ": "e", "ã": "a", "õ": "o"}.get(c, c)
        out.append("".join(x for x in unicodedata.normalize("NFD", c) if not unicodedata.combining(x)))
    return "".join(out)


def ecrire_index(sortie: Path, entrees: list[dict]) -> None:
    """static/recherche-index.js : un script plutôt qu'un JSON, pour que la recherche marche aussi
    quand le site est ouvert en local (fetch est refusé sur file://)."""
    livres = [{k: e[k] for k in ("corpus", "id", "titre", "annee")} for e in entrees]
    segs = [[i, sid, r, o] for i, e in enumerate(entrees) for sid, r, o in e["phrases"]]
    donnees = json.dumps({"livres": livres, "segs": segs}, ensure_ascii=False, separators=(",", ":"))
    (sortie / "static" / "recherche-index.js").write_text(f"window.INDEX_RECHERCHE = {donnees};\n", encoding="utf-8")


def page_recherche() -> str:
    return """
<section class="recherche">
  <h1>Rechercher</h1>
  <form class="champ-recherche" role="search" onsubmit="return false">
    <input type="search" id="q" placeholder="mot, ou « expression exacte » entre guillemets" autocomplete="off" autofocus>
  </form>
  <p class="aide">On cherche à la fois dans le texte normalisé et dans le texte diplomatique, sans tenir compte
  des majuscules, des accents ni des graphies anciennes : <em>roy</em> trouve aussi <em>Roi</em> et <em>ROY</em>,
  <em>vniuersel</em> trouve <em>universel</em> (ſ = s, u = v, i = j). Plusieurs mots : les phrases qui les contiennent tous.</p>
  <p id="bilan" class="bilan" aria-live="polite"></p>
  <div id="resultats"></div>
</section>"""


# --------------------------------------------------------------------------- gabarits
def gabarit(titre: str, racine: str, contenu: str, scripts: tuple[str, ...] = (), classe: str = "") -> str:
    js = "".join(f'<script src="{racine}static/{s}" defer></script>' for s in scripts)
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(titre)}</title>
<link rel="stylesheet" href="{racine}static/style.css">
{js}
</head>
<body class="{classe}">
<header class="bandeau">
  <a class="marque" href="{racine}index.html"><span class="e">e-</span>schato</a>
  <nav>
    <a href="{racine}libelles/index.html">Libelles</a>
    <a href="{racine}methode.html">Méthode</a>
    <a href="{racine}recherche.html">Rechercher</a>
  </nav>
</header>
<main>
{contenu}
</main>
<footer class="pied">
  <p><span class="marque-pied"><span class="e">e-</span>schato</span> · Eschatologie et présence de l'Apocalypse dans les textes du XVIe siècle</p>
  <p>Éditions sous licence <a href="https://creativecommons.org/licenses/by/4.0/deed.fr" rel="license">CC BY 4.0</a>. Les fac-similés sont diffusés par les bibliothèques qui conservent les exemplaires, à leurs conditions.</p>
  <p>Équipe : <a href="https://gabays.github.io/">Simon Gabay</a> (Université de Genève) et Lorenzo Comensoli Antonini (Scuola Normale Superiore).</p>
</footer>
</body>
</html>
"""


def page_accueil(corpus: dict[str, list[dict]]) -> str:
    cartes = []
    for nom, conf in CORPUS.items():
        livres = corpus.get(nom, [])
        if livres:
            annees = sorted(int(m["annee"]) for m in livres if str(m["annee"]).isdigit())
            span = f" · {annees[0]}–{annees[-1]}" if annees else ""
            cartes.append(f"""<a class="carte" href="{nom}/index.html">
  <h3>{esc(conf['titre'])}</h3><p>{esc(conf['presentation'])}</p>
  <p class="carte-chiffres">{len(livres)} textes{span}</p></a>""")
        else:
            cartes.append(f"""<div class="carte a-venir">
  <h3>{esc(conf['titre'])}</h3><p>{esc(conf['presentation'])}</p>
  <p class="carte-chiffres">À venir</p></div>""")
    return f"""
<section class="accroche">
  <h1><span class="e">e-</span>schato</h1>
  <p class="sous-titre">Eschatologie et présence de l'Apocalypse dans les textes du XVIe siècle</p>
</section>
<section class="colonne">
  <p class="chapeau">e-schato étudie la manière dont la fin des temps et l'Apocalypse traversent les textes
  imprimés en France au XVIe siècle. Le site publie les corpus du projet en édition numérique :
  chaque texte se lit en version normalisée ou diplomatique, à côté de la numérisation de l'exemplaire.</p>
  <p class="a-completer">Présentation scientifique du projet : à compléter.</p>
</section>
<section class="colonne">
  <h2 class="rubrique">Corpus</h2>
  <div class="cartes">{''.join(cartes)}</div>
</section>"""


def page_methode() -> str:
    etapes = [
        ("Sources", "Les exemplaires sont repérés dans l'Universal Short Title Catalogue (USTC) et lus "
                    "directement sur les serveurs IIIF des bibliothèques (Internet Archive, Bayerische Staatsbibliothek). "
                    "Les images ne sont pas recopiées : le fac-similé affiché vient de la bibliothèque."),
        ("Mise en page", "Les zones de chaque page (titre, texte, titre courant, signature, ornement…) sont "
                         "détectées par D-FINE, entraîné sur les classes SegmOnto du projet LADaS ; les lignes par kraken."),
        ("Reconnaissance du texte", "Le texte est lu par kraken avec le modèle CATMuS, qui garde les graphies "
                                    "anciennes (ſ, u/v, i/j, tildes). Les lettrines sont lues à part."),
        ("Relecture de l'OCR", "Un modèle de langue local (Qwen3.5) signale les lignes probablement mal lues "
                               "et propose une correction ; chaque proposition est acceptée, refusée ou corrigée à la main."),
        ("Encodage TEI", "Les pages sont converties en TEI par LADAS2TEI, puis le texte est découpé en segments, "
                         "chacun sous deux formes : diplomatique (<orig>) et normalisée (<reg>)."),
        ("Normalisation", "La forme normalisée est produite par FreEMnorm (modèle M2M100), puis relue : "
                          "Qwen3.5 signale les segments douteux et chaque cas est tranché à la main."),
    ]
    items = "".join(f"<li><h3>{esc(t)}</h3><p>{esc(d)}</p></li>" for t, d in etapes)
    return f"""
<section class="colonne">
  <h1>Méthode</h1>
  <p class="chapeau">Les éditions sont produites par une chaîne de traitement locale, de l'image à la TEI.
  Toutes les corrections sont validées par une personne : les modèles proposent, ils ne décident pas.</p>
  <ol class="etapes">{items}</ol>
  <h2 class="rubrique">Lire une édition</h2>
  <ul class="liste">
    <li><b>Normalisé</b> : orthographe modernisée, pour la lecture et la recherche.</li>
    <li><b>Diplomatique</b> : le texte tel qu'imprimé, avec ses fins de ligne, ses abréviations et ses graphies.</li>
    <li>Au survol d'un passage normalisé, la forme diplomatique s'affiche.</li>
    <li>Les normalisations automatiques non relues peuvent être signalées (case « Signaler l'incertain »).</li>
  </ul>
  <p>Les éditions (TEI et pages du site) sont publiées sous licence <a href="https://creativecommons.org/licenses/by/4.0/deed.fr" rel="license">Creative Commons Attribution 4.0 International (CC BY 4.0)</a>.</p>
  <p class="a-completer">Conventions de normalisation, liens vers les dépôts (chaîne, corpus, données d'entraînement) : à compléter.</p>
</section>"""


def page_a_venir(nom: str) -> str:
    conf = CORPUS[nom]
    return f"""
<section class="colonne">
  <nav class="fil"><a href="../index.html">Accueil</a> › {esc(conf['titre'])}</nav>
  <h1>{esc(conf['titre'])}</h1>
  <p class="chapeau">{esc(conf['presentation'])}</p>
  <p>Les premières éditions seront publiées ici prochainement.</p>
</section>"""


MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def date_fr(iso: str) -> str:
    """2026-12-10 -> 10 décembre 2026."""
    try:
        a, m, j = iso[:10].split("-")
        return f"{int(j)} {MOIS[int(m) - 1]} {a}"
    except (ValueError, IndexError):
        return iso


def totaux(livres: list[dict]) -> str:
    """« 17 documents · 1 204 pages » (même texte que compter() dans static/catalogue.js)."""
    def n(x: int, mot: str) -> str:
        return f"{x:,}".replace(",", "\u202f") + f"\u00a0{mot}{'s' if x > 1 else ''}"
    return f"{n(len(livres), 'document')} · {n(sum(m['pages'] for m in livres), 'page')}"


def page_catalogue(nom: str, livres: list[dict]) -> str:
    conf = CORPUS[nom]
    lignes = []
    for m in sorted(livres, key=lambda m: (str(m["annee"]), m["titre"])):
        ustc = (f'<a href="https://www.ustc.ac.uk/editions/{esc(m["ustc"])}" target="_blank" rel="noopener">{esc(m["ustc"])}</a>'
                if m["ustc"] else '<span class="vide" title="Pas de notice USTC dans la liste">—</span>')
        etat = ('<span class="badge oui" title="Normalisation contrôlée à la main">oui</span>' if m["norm_relue"]
                else '<span class="badge non" title="Normalisation automatique, pas encore contrôlée">non</span>')
        lignes.append(f"""<tr>
  <td class="num">{esc(m['annee'])}</td>
  <td><a href="{esc(m['id'])}.html">{esc(m['titre'])}</a></td>
  <td class="num">{ustc}</td><td class="num">{m['pages']}</td><td>{etat}</td>
  <td class="date" data-val="{esc(m['publie_le'])}"{f' title="mis à jour le {date_fr(m["maj_le"])}"' if m['maj_le'] else ''}>{date_fr(m['publie_le'])}</td></tr>""")
    return f"""
<section class="large">
  <nav class="fil"><a href="../index.html">Accueil</a> › {esc(conf['titre'])}</nav>
  <h1>{esc(conf['titre'])}</h1>
  <p class="chapeau">{esc(conf['presentation'])}</p>
  <div class="filtre">
    <input type="search" id="filtre" placeholder="Filtrer par titre, année, n° USTC…" autocomplete="off">
    <span id="compte" aria-live="polite">{totaux(livres)}</span>
  </div>
  <table class="catalogue" id="catalogue">
    <thead><tr>
      <th data-tri="num" class="num">Année</th><th data-tri="txt">Titre</th>
      <th data-tri="num" class="num">USTC</th><th data-tri="num" class="num">Pages</th><th data-tri="txt" title="Normalisation contrôlée à la main (et non seulement automatique)">Contrôlé</th>
      <th data-tri="txt">Publication</th>
    </tr></thead>
    <tbody>{''.join(lignes)}</tbody>
  </table>
</section>"""


def page_texte(nom: str, m: dict, corps: str, pages: list[dict]) -> str:
    conf = CORPUS[nom]
    meta = [esc(m["annee"])] if m["annee"] else []
    if m["ustc"]:
        meta.append(f'<a href="https://www.ustc.ac.uk/editions/{esc(m["ustc"])}" target="_blank" rel="noopener">USTC {esc(m["ustc"])}</a>')
    if m["numerisation"]:
        meta.append(f'<a href="{esc(m["numerisation"])}" target="_blank" rel="noopener">Numérisation{" : " + esc(m["source"]) if m["source"] else ""}</a>')
    meta.append(f'<a href="tei/{esc(m["id"])}.xml" download>TEI</a>')
    if m["publie_le"]:
        meta.append(f"publié le {date_fr(m['publie_le'])}" + (f", mis à jour le {date_fr(m['maj_le'])}" if m["maj_le"] else ""))
    relu = ("Normalisation relue" if m["norm_relue"]
            else f"Normalisation automatique ({m['regs_relus']} segment{'s' if m['regs_relus'] > 1 else ''} relu{'s' if m['regs_relus'] > 1 else ''} sur {m['segments']})")
    return f"""
<section class="texte">
  <nav class="fil"><a href="../index.html">Accueil</a> › <a href="index.html">{esc(conf['titre'])}</a></nav>
  <h1 class="titre-texte">{esc(m['titre'])}</h1>
  <p class="meta">{' · '.join(meta)}</p>
  <p class="meta etat">{esc(relu)}</p>
  <div class="outils" role="toolbar">
    <div class="bascule" role="group" aria-label="Forme du texte">
      <button type="button" data-mode="reg" aria-pressed="true">Normalisé</button>
      <button type="button" data-mode="orig" aria-pressed="false">Diplomatique</button>
    </div>
    <label class="case"><input type="checkbox" id="incertain"> Signaler l'incertain</label>
    <label class="case"><input type="checkbox" id="voir-fac" checked> Fac-similé</label>
  </div>
  <div class="lecture">
    <article class="edition mode-reg" id="edition">{corps}</article>
    <aside class="facsimile" id="facsimile">
      <div class="fac-collant">
        <div class="fac-nav">
          <button type="button" id="fac-prec" aria-label="Page précédente">‹</button>
          <span id="fac-n"></span>
          <button type="button" id="fac-suiv" aria-label="Page suivante">›</button>
        </div>
        <a id="fac-lien" target="_blank" rel="noopener" title="Ouvrir l'image en grand"><img id="fac-img" alt="Fac-similé de la page"></a>
        <p class="fac-source">Image : {esc(m['source'] or 'bibliothèque d’origine')} (IIIF)</p>
      </div>
    </aside>
  </div>
  <script type="application/json" id="pages">{json.dumps(pages, ensure_ascii=False)}</script>
</section>"""


# --------------------------------------------------------------------------- construction
def construire(sources: dict[str, Path], sortie: Path) -> None:
    if sortie.exists():
        shutil.rmtree(sortie)
    (sortie / "static").mkdir(parents=True)
    for f in (ICI / "static").iterdir():
        shutil.copy(f, sortie / "static" / f.name)
    corpus: dict[str, list[dict]] = {}
    index: list[dict] = []
    for nom, dossier in sources.items():
        fichiers = trouver_tei(dossier)
        if not fichiers:
            print(f"{nom} : aucune TEI dans {dossier}", file=sys.stderr)
            (sortie / nom).mkdir(parents=True)  # le lien du bandeau ne doit pas mener à une erreur 404
            (sortie / nom / "index.html").write_text(
                gabarit(f"{CORPUS[nom]['titre']} — e-schato", "../", page_a_venir(nom)), encoding="utf-8")
            continue
        (sortie / nom / "tei").mkdir(parents=True)
        livres = []
        for f in fichiers:
            root = etree.parse(str(f)).getroot()
            m = metadonnees(root, f)
            r = Rendu()
            corps = r.corps(root)
            (sortie / nom / f"{m['id']}.html").write_text(
                gabarit(f"{m['titre']} — e-schato", "../", page_texte(nom, m, corps, r.pages), ("texte.js",), "page-texte"),
                encoding="utf-8")
            shutil.copy(f, sortie / nom / "tei" / f"{m['id']}.xml")
            livres.append(m)
            index.append({"corpus": nom, "id": m["id"], "titre": m["titre"], "annee": m["annee"],
                          "phrases": phrases(root)})
        corpus[nom] = livres
        (sortie / nom / "index.html").write_text(
            gabarit(f"{CORPUS[nom]['titre']} — e-schato", "../", page_catalogue(nom, livres), ("catalogue.js",)),
            encoding="utf-8")
        print(f"{nom} : {len(livres)} textes")
    (sortie / "index.html").write_text(gabarit("e-schato", "", page_accueil(corpus), (), "page-accueil"), encoding="utf-8")
    (sortie / "methode.html").write_text(gabarit("Méthode — e-schato", "", page_methode()), encoding="utf-8")
    ecrire_index(sortie, index)
    (sortie / "recherche.html").write_text(
        gabarit("Rechercher — e-schato", "", page_recherche(), ("recherche-index.js", "recherche.js"), "page-recherche"),
        encoding="utf-8")
    (sortie / ".nojekyll").write_text("", encoding="utf-8")
    print(f"site écrit dans {sortie}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", action="append", default=[], metavar="NOM=DOSSIER",
                    help="corpus à publier (répétable) ; par défaut, les dépôts voisins")
    ap.add_argument("--sortie", type=Path, default=ICI / "_site")
    args = ap.parse_args()
    sources = {}
    for c in args.corpus:
        nom, _, dossier = c.partition("=")
        if nom not in CORPUS:
            ap.error(f"corpus inconnu : {nom} (connus : {', '.join(CORPUS)})")
        sources[nom] = Path(dossier)
    if not sources:
        for nom, conf in CORPUS.items():
            if trouver_tei(conf["dossier"]):
                sources[nom] = conf["dossier"]
            elif nom in PROTOTYPE and trouver_tei(PROTOTYPE[nom]):
                print(f"{nom} : dépôt du corpus vide, prototype construit avec les TEI de travail ({PROTOTYPE[nom]})",
                      file=sys.stderr)
                sources[nom] = PROTOTYPE[nom]
    construire(sources, args.sortie)


if __name__ == "__main__":
    main()
