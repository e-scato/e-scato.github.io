# e-schato — site

Site du projet **e-schato** (eschatologie et présence de l'Apocalypse dans les textes du XVIe siècle) : éditions numériques des corpus, produites à partir des fichiers TEI.

Le site est statique, sans framework : un script Python (`construire.py`) transforme les TEI en pages HTML, avec une feuille de style et deux petits scripts (`static/`).

## Pages

- **Accueil** : présentation du projet et des corpus.
- **Méthode** : la chaîne de traitement, de l'image à la TEI.
- **Catalogue** de chaque corpus : année, titre, n° USTC, nombre de pages, état de la normalisation. Le tableau se filtre et se trie.
- **Édition** de chaque texte :
  - texte **normalisé** ou **diplomatique** ;
  - fac-similé IIIF chargé depuis la bibliothèque d'origine et synchronisé avec la lecture ;
  - normalisations incertaines signalées à la demande ;
  - forme diplomatique au survol ;
  - TEI téléchargeable.

## Identifiants

Chaque texte a un identifiant public, qui sert de nom à son fichier TEI et d'adresse à sa page : `ustc-<n°>` (notice de l'Universal Short Title Catalogue) ou, pour un texte absent de l'USTC, `eschato-<NNNN>`. Exemple : `libelles/ustc-10933.html`. Le bouton « Publier » du tableau de bord de la chaîne attribue l'identifiant, qui ne change plus ensuite. Le prototype construit avec les TEI de travail utilise encore les identifiants des numérisations (Internet Archive, BSB).

## Construire

```bash
pip install -r requirements.txt
python construire.py                                          # corpus des dépôts voisins (../corpus-libelles/tei)
python construire.py --corpus libelles=chemin/vers/tei        # ou un dossier précis
python -m http.server 8770 --directory _site                  # puis http://localhost:8770
```

Tant que le dépôt du corpus est vide, `construire.py` prend les TEI du dossier de travail (`../travail/output`) : c'est le prototype. Les TEI de travail contiennent encore des champs internes (note de l'Excel, lien de secours, « Document de travail non publié »). Un site construit ainsi ne doit pas être mis en ligne.

## Publication

`.github/workflows/pages.yml` construit le site sur GitHub à chaque modification et le publie sur GitHub Pages. Il récupère d'abord les TEI du dépôt `corpus-libelles` de la même organisation.

Pour l'activer, aller dans *Settings → Pages → Source* et choisir « GitHub Actions ». Un dépôt de corpus peut relancer la publication en envoyant un événement `repository_dispatch` de type `corpus-mis-a-jour`.

## Ajouter un corpus

1. Ajouter une entrée dans `CORPUS`, en haut de `construire.py` : dossier, titre, présentation.
2. Ajouter une étape de récupération dans le workflow.
3. Ajouter l'option `--corpus` correspondante.

## Licence

Éditions (TEI et pages) sous licence CC BY 4.0. Les fac-similés restent diffusés par les bibliothèques, à leurs conditions.

## À compléter

Présentation scientifique, équipe, institution, manière de citer, conventions de normalisation, liens vers les dépôts (chaîne, corpus, données d'entraînement).

## Recherche

`recherche.html` cherche dans tous les textes, côté navigateur (pas de serveur). `construire.py` écrit l'index
`static/recherche-index.js` : toutes les phrases (segments), texte normalisé et diplomatique (césures recollées,
titres courants et tampons exclus). La recherche ignore majuscules, accents et graphies anciennes (ſ = s, u = v,
i = j : `plier()`, à garder identique dans `construire.py` et `static/recherche.js`) ; plusieurs mots = tous présents ;
« expression exacte » entre guillemets. Un résultat ouvre le livre sur la phrase (`<id>.html?vue=orig#<xml:id>`).
L'index fait environ 70 Ko pour six livres : à découper par corpus quand il grossira.
