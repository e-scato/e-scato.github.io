"""Tests du rendu HTML : un test par demande sur ce qui s'affiche dans chaque vue.

Lancer :  ../chaine/.venv/bin/python -m pytest -q tests
La vue normalisée masque ce qui porte la classe « diplo », « fw » ou « pb-orig » (cf. static/style.css)."""
import sys
from pathlib import Path

from lxml import etree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from construire import Rendu  # noqa: E402

TEI = "http://www.tei-c.org/ns/1.0"
CSS = (Path(__file__).resolve().parent.parent / "static" / "style.css").read_text(encoding="utf-8")


def rendu(body: str) -> str:
    root = ET.fromstring(f'<TEI xmlns="{TEI}"><text><body><div>{body}</div></body></text></TEI>')
    return Rendu().corps(root)


def test_artefact_de_numerisation_invisible():
    # 2026-12-10, Mélusine : tampons BSB, codes-barres
    assert "Bayer" not in rendu('<p><lb/>Texte.<fw type="digitisation-artefact"><lb/>Bayer Staatsbibliothek</fw></p>')


def test_numero_de_page_invisible():
    assert "17" not in rendu('<p><lb/>Texte.<milestone unit="page" n="17"/></p>')


def test_signature_et_titre_courant_en_diplomatique_seulement():
    h = rendu('<p><lb/>Texte.<fw type="quiremarks"><lb/>A ij</fw></p>')
    assert 'class="fw"' in h and "A ij" in h
    assert ".mode-reg .fw { display: none; }" in CSS


def test_note_manuscrite_ornement_en_diplomatique_seulement():
    # 2026-12-10 : la vue normalisée n'affiche que le texte
    h = rendu('<note type="handwritten"><lb/>Kn. 399.</note><figure/>')
    assert h.count("diplo") == 2
    assert ".mode-reg .diplo { display: none; }" in CSS


def test_note_imprimee_partout():
    assert "diplo" not in rendu('<note><lb/>Note en marge.</note>')


def test_paragraphe_style_en_italique():
    # 2026-12-10, ustc-10933 : MainZone-PStyled (« Signé, sur le repli. »)
    assert 'class="styled"' in rendu('<p rend="styled"><lb/>Signé, ſur le repli.</p>')
    assert ".styled { font-style: italic; }" in CSS


def test_nom_du_projet():
    # 2026-12-10 : projet renommé e-schato ; le logo écrit le nom en deux morceaux (« e- » + « schato »)
    from construire import gabarit
    h = gabarit("Essai", "", "<p>x</p>")
    assert "scato" not in h.replace("schato", "")
    assert h.count('<span class="e">e-</span>schato') == 2


# ---------------------------------------------------------------- recherche (2026-12-10)

def test_phrases_pour_la_recherche():
    from construire import phrases
    root = ET.fromstring(
        f'<TEI xmlns="{TEI}"><text><body><p><seg xml:id="s1"><orig>il ſe fortifie¬<fw type="runningTitle">'
        f'<lb/>HISTOIRE</fw><pb n="2"/><lb/>roit au Roy</orig><reg>il se fortifierait au Roi</reg></seg></p>'
        f'</body></text></TEI>')
    ((sid, reg, orig),) = phrases(root)
    assert sid == "s1" and reg == "il se fortifierait au Roi"
    assert orig == "il ſe fortifieroit au Roy"  # titre courant exclu, césure recollée


def test_plier_graphies_anciennes():
    from construire import plier
    assert plier("ROY") == plier("roy") == "roy"
    assert plier("Vniuerſel") == plier("universel")
    assert plier("Déclaration") == "declaration"
    assert plier("mandẽment") == "mandement"


def test_plier_identique_en_javascript():
    # la recherche se fait dans le navigateur : plier() de recherche.js doit suivre celui de construire.py
    js = (Path(__file__).resolve().parent.parent / "static" / "recherche.js").read_text(encoding="utf-8")
    for paire in ('"ſ": "s"', '"v": "u"', '"j": "i"', '"æ": "ae"', '"œ": "oe"'):
        assert paire in js


def test_page_recherche_et_lien_du_bandeau(tmp_path):
    from construire import construire
    corpus = tmp_path / "tei"
    corpus.mkdir()
    (corpus / "ustc-1.xml").write_text(
        f'<TEI xmlns="{TEI}"><teiHeader><fileDesc><titleStmt><title>Essai</title></titleStmt></fileDesc></teiHeader>'
        f'<text><body><p><seg xml:id="s1"><orig>Roy</orig><reg>Roi</reg></seg></p></body></text></TEI>',
        encoding="utf-8")
    construire({"libelles": corpus}, tmp_path / "site")
    assert (tmp_path / "site" / "recherche.html").exists()
    idx = (tmp_path / "site" / "static" / "recherche-index.js").read_text(encoding="utf-8")
    assert idx.startswith("window.INDEX_RECHERCHE = ") and '"s1","Roi","Roy"' in idx
    assert 'href="recherche.html">Rechercher</a>' in (tmp_path / "site" / "index.html").read_text(encoding="utf-8")


def test_tampon_jamais_affiche():
    # 2026-12-10, Mélusine : tampon « Bayer Staatsbibliothek » = StampZone (guide LADaS), invisible dans les deux vues
    h = rendu('<p><lb/>Texte.<stamp><lb/>Bayer Staatsbibliothek</stamp></p>')
    assert "Bayer" not in h and "cachet" not in h


def test_date_de_publication():
    # 2026-12-10 : date de publication dans le catalogue (première publication ; reprise en infobulle)
    from pathlib import Path as P
    from construire import date_fr, metadonnees
    root = ET.fromstring(f'''<TEI xmlns="{TEI}"><teiHeader><revisionDesc>
<change when="2026-12-01">Génération automatique du TEI</change>
<change when="2026-12-03">Publication dans le corpus e-schato sous l'identifiant eschato-0001</change>
<change when="2026-12-03">Republication dans le corpus e-schato sous l'identifiant eschato-0001</change>
<change when="2026-12-09">Republication dans le corpus e-schato sous l'identifiant eschato-0001</change>
</revisionDesc></teiHeader><text><body/></text></TEI>''')
    m = metadonnees(root, P("eschato-0001.xml"))
    assert (m["publie_le"], m["maj_le"]) == ("2026-12-03", "2026-12-09")
    assert date_fr("2026-12-03") == "3 décembre 2026"


def test_saut_de_page_en_fin_de_segment_apres_lui():
    # 2026-12-10 : « p. 2 » affiché avant « AVEC PRIVILÈGE. » (dernier segment de la page de titre)
    h = rendu('<ab><seg><orig><lb/>AVEC PRIVILEGE.<pb n="2"/><fw type="runningTitle">EXTRAICT</fw></orig>'
              '<reg>AVEC PRIVILÈGE.</reg></seg></ab>')
    assert h.index("PRIVILÈGE") < h.index("pb-norm")
    h = rendu('<p><seg><orig><lb/>Le Roy<pb n="2"/><lb/>veut.</orig><reg>Le Roi veut.</reg></seg></p>')
    assert h.index("pb-norm") < h.index("Le Roi veut")


def test_totaux_du_catalogue():
    from construire import totaux
    assert totaux([{"pages": 8}, {"pages": 1200}]) == "2\u00a0documents · 1\u202f208\u00a0pages"
    assert totaux([{"pages": 1}]) == "1\u00a0document · 1\u00a0page"
