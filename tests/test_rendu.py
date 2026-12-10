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


def test_note_manuscrite_cachet_ornement_en_diplomatique_seulement():
    # 2026-12-10 : la vue normalisée n'affiche que le texte
    h = rendu('<note type="handwritten"><lb/>Kn. 399.</note><stamp><lb/>6</stamp><figure/>')
    assert h.count("diplo") == 3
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
