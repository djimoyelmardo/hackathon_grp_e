# Carbone des sols du Sicoval : 2019, 2022 et scénarios 2031

### 🌍 [Ouvrir l'application en ligne](https://djimoyelmardo.github.io/hackathon_grp_e/)

Travail du **groupe E** au hackathon Géodatalab 2026, pour le défi de l'AUAT (agence d'urbanisme et
d'aménagement Toulouse aire métropolitaine) : cartographier les stocks de carbone des sols du Sicoval
(36 communes) à une échelle infracommunale, mesurer leur évolution et simuler l'artificialisation des
zones à urbaniser (zones AU) des PLU.

## Voir l'application

En ligne : https://djimoyelmardo.github.io/hackathon_grp_e/

Hors ligne : télécharger le dépôt, puis ouvrir `web/index.html` dans un navigateur. Aucune installation n'est
nécessaire ; une connexion internet sert seulement aux fonds de carte de l'IGN.

- **Présentation** : contexte, méthodologie (processus et usage de l’IA), résultats reliés à la carte.
- **Carte interactive** : stocks, densités, variations, bilan simulé de chaque zone AU, en une ou plusieurs couches.
  Le bouton « Comparer 2019 et 2022 » fait glisser les photographies aériennes et l'occupation du sol
  avant / après ([lien direct](https://djimoyelmardo.github.io/hackathon_grp_e/#comparaison)).
- **Stocks 2022, Évolution 2019-2022, Scénarios 2031** : tableaux de bord filtrables par commune, avec une
  fiche PDF par zone AU.

## Résultats principaux

| Indicateur | Valeur |
|---|---|
| Stock de carbone des sols en 2022 | 1 212 392 tC, soit 48,45 tC/ha |
| Variation 2019-2022 | −1 482 tC (−0,12 %) |
| Surface artificialisée 2019-2022 | 83,1 ha |
| Sols non artificialisés des 59 zones AU | 179,6 ha, 8 461 tC |

| Scénario 2031 (part imperméabilisée) | 50 % | 70 % | 100 % |
|---|---|---|---|
| Surface imperméabilisée créée | 89,8 ha | 125,7 ha | 179,6 ha |
| Bilan de carbone des sols | +427 tC (+5,0 %) | −973 tC (−11,5 %) | −3 072 tC (−36,3 %) |

Le bilan devient négatif au-delà de 56 % de surface imperméabilisée. Le gain à 50 % est un potentiel
à l'équilibre : il suppose des espaces verts en partie arborés, sur des sols préservés, et des décennies.

## Méthode

1. Chaque polygone de l'OCS GE (couverture × usage du sol, 2019 et 2022) est rattaché à un poste d'ALDO
   par la table de correspondance de la méthode MUSE.
2. Il reçoit le stock de référence ALDO de sa commune, en tC/ha (sol, de 0 à 30 cm).
3. Stock = surface (ha) × référence (tC/ha) ; variation = stock 2022 − stock 2019.
4. Scénarios 2031 : toute la surface non artificialisée des zones AU est artificialisée. Le taux est la
   part **imperméabilisée** ; le reste devient des espaces verts, moitié arbustifs, moitié arborés.

Limites : références moyennes et non mesures de terrain ; litière, arbres et haies non comptés ; seules
les zones AU sont simulées ; les bilans sont des variations potentielles à l'équilibre, pas des
émissions annuelles.

## Contenu du dépôt

| Dossier | Contenu |
|---|---|
| `web/` | application (page, données GeoJSON, fiches des zones AU, MapLibre GL JS) |
| `donnees/` | données sources limitées au Sicoval ([liste, producteurs et licences](donnees/README.md)) |
| `scripts/` | chaîne de traitement PyQGIS, numérotée dans l'ordre d'exécution |
| `resultats/` | couches de résultats légères (densités communales, scénarios des zones AU) et styles QGIS |

Les GeoPackage de résultats les plus lourds ne sont pas versionnés : les scripts les recréent.

## Refaire les calculs

Windows, QGIS 3.44 LTR. Les chemins sont en constantes en tête des scripts : adapter `RACINE` au dossier du dépôt.

```powershell
$q = "C:\Program Files\QGIS 3.44.13\bin\python-qgis-ltr.bat"
& $q scripts\00_telecharger_rpg.py              # RPG 2019 et 2022 (préparation, hors calcul du stock)
& $q scripts\01_preparation_donnees.py          # préparation et contrôles des données
& $q scripts\03_calcul_stocks.py                # stocks 2019 et 2022
& $q scripts\07_evolution_2019_2022.py          # évolution
& $q scripts\09_scenarios_2031.py               # scénarios des zones AU
& $q scripts\10_figures_phase5.py toutes        # fiches des zones AU
& $q scripts\12_export_carte_web.py             # données et page de l'application
```

## Crédits

Réalisé avec l’assistance de l’IA Claude (Anthropic) pour les scripts, l’application et la rédaction ; la
méthode, les choix et la responsabilité des résultats sont ceux du groupe.

© 2026 Groupe E, hackathon Géodatalab. Ce n'est pas une publication de l'AUAT ni du Sicoval.

Données © IGN (OCS GE, BD TOPO, Licence Ouverte Etalab 2.0 ; fonds de carte Géoplateforme), © ADEME
(ALDO), table de correspondance du projet CartoMUSE (Andrianjara et al., 2025), zonage des PLU du
Géoportail de l'urbanisme. Cartographie : MapLibre GL JS (licence BSD 3-Clause). Les logos restent la
propriété de leurs titulaires.
