# Données sources

Données utilisées par les scripts, limitées au territoire du Sicoval (36 communes). Les couches sont en
Lambert-93 (EPSG:2154).

| Fichier | Contenu | Producteur | Conditions | Source |
|---|---|---|---|---|
| `DATA/OCSGENG_2019_Sicoval.shp`, `OCSGENG_2022_Sicoval.shp` | Occupation du sol à grande échelle (couverture et usage) | IGN | Licence Ouverte 2.0 | [OCS GE](https://geoservices.ign.fr/ocsge) |
| `DATA/DIFF_OCSGENG_2019-2022_Sicoval.shp` | Différences entre les deux millésimes (contrôle) | IGN | Licence Ouverte 2.0 | [OCS GE](https://geoservices.ign.fr/ocsge) |
| `DATA/communes_bdtopo_ca_du_sicoval.shp`, `contour_bdtopo_ca_du_sicoval.shp` | Communes et contour du Sicoval (BD TOPO) | IGN | Licence Ouverte 2.0 | [BD TOPO](https://geoservices.ign.fr/bdtopo) |
| `DATA/zone_U_AU_Sicoval_Octobre_2026.gpkg` | Zones U et AU des PLU, octobre 2026 | Communes du Sicoval | Documents d'urbanisme publics | [Géoportail de l'urbanisme](https://www.geoportail-urbanisme.gouv.fr/) |
| `DATA/Tables_corres_OCSGE_sicoval.xlsx`, feuille `stocks_communes_2023` | Stocks de référence et stocks ALDO 2023 par commune | ADEME | © ADEME, données ouvertes | [ALDO](https://data.ademe.fr/datasets/aldo-stocks-de-carbone) |
| `DATA/Tables_corres_OCSGE_sicoval.xlsx`, feuille `tab_corres_aldo_ocsge` | Correspondance OCS GE → postes ALDO | Projet CartoMUSE (Andrianjara et al., 2025), table transmise par l'AUAT | © auteurs du projet | |
| `DATA/BD_FORET_2019.gpkg` | Formations végétales | IGN | Licence Ouverte 2.0 | [BD Forêt](https://geoservices.ign.fr/bdforet) |
| `DATA/r_zhumides_Sicoval.shp` | Inventaire des zones humides | Conseil départemental de la Haute-Garonne | Licence Ouverte 2.0 | [data.gouv.fr](https://www.data.gouv.fr/datasets/zones-humides-inventaire-haute-garonne) |
| `DATA/RPG_Parcelles_Sicoval.gpkg`, `REF_CULTURES_GROUPES_CULTURES_2025.csv` | Parcelles agricoles et codes des cultures | IGN, ASP | Licence Ouverte 2.0 | [RPG](https://geoservices.ign.fr/rpg) |
| `externes/rpg_2019_2022_sicoval.gpkg` | RPG 2019 et 2022, téléchargés par le script 00 | IGN, ASP | Licence Ouverte 2.0 | [RPG](https://geoservices.ign.fr/rpg) |

La BD Forêt, les zones humides et le RPG sont préparés par le script 01, mais **n'entrent pas dans le calcul
final des stocks**.

## Ce qui n'est pas ici

- **Classeur d'origine `Tables_corres_OCSGE.xlsx`** (France entière) : remplacé par un extrait limité au
  Sicoval, aux valeurs inchangées. Le script 01 utilise l'original s'il est présent, sinon l'extrait.
- **Documents du défi et notices en PDF** : droits de reproduction réservés.
