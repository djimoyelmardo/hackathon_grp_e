# -*- coding: utf-8 -*-
# ============================================================
# HACKATHON GEODATALAB 2026 - Défi AUAT « stocks de carbone des sols du Sicoval »
# 07 - Phase 4 : évolution des stocks 2019 -> 2022 et décomposition de la variation
#
# Entrée : resultats/carbone_sicoval.gpkg (stocks_2019, stocks_2022, carreaux_200m,
#          communes) ; donnees/DATA/DIFF_OCSGENG_2019-2022_Sicoval.shp (contrôle).
# Principe : superposition (native:intersection) des polygones de stock 2019 et 2022 ;
#   chaque morceau garde son occupation et sa densité (tC/ha) aux deux dates.
#   Variation = surface x (densité 2022 - densité 2019), à références constantes : c'est
#   une variation POTENTIELLE de stock à l'équilibre, pas une émission annuelle.
#   Origine de la variation (hiérarchie) :
#     1. code OCS GE (CS ou US) modifié = changement observé sur le terrain :
#        artificialisation (non artificiel -> artificiel), renaturation (inverse),
#        évolution dans l'artificiel, autre changement agricole ou naturel ;
#     2. code OCS GE identique mais poste final différent = reclassement déclaratif
#        (prairie déclarée au RPG une année et pas l'autre) ;
#     3. sinon : inchangé.
# Sorties (GeoPackage) : evolution_2019_2022 (morceaux modifiés), bilan_evolution,
#   matrice_transitions, communes_evolution, carreaux_evolution.
# Exécution (PowerShell) :
#   & "C:\Program Files\QGIS 3.44.13\bin\python-qgis-ltr.bat" scripts\07_evolution_2019_2022.py
# ============================================================
# ------------------------------------------------------------
# HISTORIQUE DES VERSIONS (anciennes versions : old/)
#   v1 02/12/2026 : création.
# ------------------------- fin de l'historique ---------------
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import outils_carto as oc  # noqa: E402

APP = oc.demarrer_qgis(gui=False)
import processing  # noqa: E402
from qgis.core import (QgsVectorLayer, QgsField, QgsFeature, QgsVectorFileWriter,  # noqa: E402
                       QgsCoordinateTransformContext, QgsProcessingFeedback, QgsGeometry,
                       QgsWkbTypes)
from qgis.PyQt.QtCore import QVariant  # noqa: E402

GPKG = oc.GPKG
DIFF = os.path.join(oc.RACINE, r"donnees\DATA\DIFF_OCSGENG_2019-2022_Sicoval.shp")
C_CO2 = 44 / 12            # conversion tC -> tCO2
SEUIL_M2 = 1.0             # morceaux de moins de 1 m² ignorés (artefacts de superposition)
CHAMPS = ["insee", "code_cs", "code_us", "poste", "groupe", "complement", "stock_tc_ha"]
FB = QgsProcessingFeedback()
EFFETS = [("artificialisation", "Artificialisation (agricole ou naturel -> artificiel)"),
          ("evolution_artificiel", "Évolution au sein de l'artificiel"),
          ("autre_changement", "Autre changement agricole ou naturel"),
          ("renaturation", "Renaturation (artificiel -> agricole ou naturel)"),
          ("reclassement_rpg", "Reclassement déclaratif (RPG)")]


def lire(nom):
    """Charge une couche du GeoPackage de résultats."""
    lyr = QgsVectorLayer(f"{GPKG}|layername={nom}", nom, "ogr")
    if not lyr.isValid():
        raise RuntimeError(f"Couche invalide : {nom}")
    return lyr


def ecrire(lyr, nom):
    """Écrit (ou remplace) une couche dans le GeoPackage de résultats."""
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName = "GPKG"
    opts.layerName = nom
    opts.actionOnExistingFile = QgsVectorFileWriter.CreateOrOverwriteLayer
    err = QgsVectorFileWriter.writeAsVectorFormatV3(lyr, GPKG, QgsCoordinateTransformContext(),
                                                    opts)
    if err[0] != QgsVectorFileWriter.NoError:
        raise RuntimeError(f"{nom} : {err}")
    print(f"  -> {nom} : {lyr.featureCount()} entités")


def couche_memoire(nom, champs, geom="MultiPolygon"):
    """Couche mémoire (EPSG:2154) avec les champs [(nom, type)]."""
    lyr = QgsVectorLayer(f"{geom}?crs=EPSG:2154" if geom else "None", nom, "memory")
    lyr.dataProvider().addAttributes([QgsField(n, t) for n, t in champs])
    lyr.updateFields()
    return lyr


def ajouter(lyr, lignes):
    """Ajoute des lignes (attributs, géométrie ou None) à une couche mémoire."""
    feats = []
    for attrs, g in lignes:
        f = QgsFeature(lyr.fields())
        f.setAttributes(attrs)
        if g is not None:
            g = QgsGeometry(g)
            g.convertToMultiType()
            f.setGeometry(g)
        feats.append(f)
    lyr.dataProvider().addFeatures(feats)
    return lyr


def artificiel(groupe):
    """Vrai si le groupe d'occupation est un espace artificialisé."""
    return (groupe or "").startswith("Artificiel")


def effet(m):
    """Origine de la variation d'un morceau (voir l'en-tête)."""
    if (m["code_cs"], m["code_us"]) != (m["n_code_cs"], m["n_code_us"]):
        a19, a22 = artificiel(m["groupe"]), artificiel(m["n_groupe"])
        if a22 and not a19:
            return "artificialisation"
        if a19 and not a22:
            return "renaturation"
        if a19 and a22:
            return "evolution_artificiel"
        return "autre_changement"
    if m["poste"] != m["n_poste"]:
        return "reclassement_rpg"
    return "inchange"


def superposer():
    """Intersection des stocks 2019 et 2022 ; renvoie la liste des morceaux."""
    print("Superposition des stocks 2019 et 2022 (quelques minutes)")
    res = processing.run("native:intersection", {
        "INPUT": lire("stocks_2019"), "OVERLAY": lire("stocks_2022"),
        "INPUT_FIELDS": CHAMPS, "OVERLAY_FIELDS": CHAMPS, "OVERLAY_FIELDS_PREFIX": "n_",
        "OUTPUT": "TEMPORARY_OUTPUT"}, feedback=FB)["OUTPUT"]
    morceaux, s_tot = [], 0.0
    for f in res.getFeatures():
        g = f.geometry()
        if g.type() != QgsWkbTypes.PolygonGeometry:
            g = g.convertToType(QgsWkbTypes.PolygonGeometry, True)
            if g is None or g.isEmpty():
                continue
        a = g.area()
        s_tot += a
        if a < SEUIL_M2:
            continue
        m = {k: f[k] for k in CHAMPS + ["n_" + c for c in CHAMPS]}
        m["surf_ha"] = a / 10000
        d19, d22 = m["stock_tc_ha"] or 0, m["n_stock_tc_ha"] or 0
        m["delta_tc"] = m["surf_ha"] * (d22 - d19)
        m["effet"] = effet(m)
        m["geom"] = g
        morceaux.append(m)
    print(f"  {len(morceaux)} morceaux, {s_tot / 10000:,.1f} ha".replace(",", " "))
    return morceaux


def controle_diff(morceaux):
    """Compare la surface des changements de code OCS GE à la couche DIFF de l'IGN."""
    diff = QgsVectorLayer(DIFF, "diff", "ogr")
    s_diff = sum(f.geometry().area() for f in diff.getFeatures()) / 10000
    s_chg = sum(m["surf_ha"] for m in morceaux
                if m["effet"] not in ("inchange", "reclassement_rpg"))
    print(f"  Contrôle : changements de code OCS GE {s_chg:.1f} ha ; couche DIFF IGN {s_diff:.1f} ha")
    return s_chg, s_diff


def ecrire_sorties(morceaux):
    """Couches et tables de la phase 4."""
    # 1. Morceaux modifiés
    champs = [("insee", QVariant.String), ("code_cs_2019", QVariant.String),
              ("code_us_2019", QVariant.String), ("code_cs_2022", QVariant.String),
              ("code_us_2022", QVariant.String), ("groupe_2019", QVariant.String),
              ("groupe_2022", QVariant.String), ("poste_2019", QVariant.String),
              ("poste_2022", QVariant.String), ("effet", QVariant.String),
              ("surf_ha", QVariant.Double), ("tc_ha_2019", QVariant.Double),
              ("tc_ha_2022", QVariant.Double), ("delta_tc", QVariant.Double),
              ("delta_tco2e", QVariant.Double)]
    modif = [m for m in morceaux if m["effet"] != "inchange"]
    ecrire(ajouter(couche_memoire("evolution_2019_2022", champs), [
        ([m["insee"], m["code_cs"], m["code_us"], m["n_code_cs"], m["n_code_us"], m["groupe"],
          m["n_groupe"], m["poste"], m["n_poste"], m["effet"], round(m["surf_ha"], 4),
          m["stock_tc_ha"], m["n_stock_tc_ha"], round(m["delta_tc"], 3),
          round(m["delta_tc"] * C_CO2, 3)], m["geom"]) for m in modif]), "evolution_2019_2022")
    # 2. Bilan par origine
    bil = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    for m in modif:
        b = bil[m["effet"]]
        b[0] += m["surf_ha"]
        b[1] += m["delta_tc"]
        b[2] += min(m["delta_tc"], 0)
        b[3] += max(m["delta_tc"], 0)
    lignes = []
    for code, lib in EFFETS:
        s, d, p, g = bil.get(code, [0, 0, 0, 0])
        lignes.append(([code, lib, round(s, 2), round(d, 1), round(d * C_CO2, 1), round(p, 1),
                        round(g, 1)], None))
        print(f"   {lib:55s} {s:7.1f} ha  {d:+9.1f} tC  (pertes {p:+.0f}, gains {g:+.0f})")
    total = sum(m["delta_tc"] for m in morceaux)
    print(f"   {'TOTAL':55s} {sum(b[0] for b in bil.values()):7.1f} ha  {total:+9.1f} tC")
    ecrire(ajouter(couche_memoire("bilan_evolution", [
        ("effet", QVariant.String), ("libelle", QVariant.String), ("surf_ha", QVariant.Double),
        ("delta_tc", QVariant.Double), ("delta_tco2e", QVariant.Double),
        ("pertes_tc", QVariant.Double), ("gains_tc", QVariant.Double)], None), lignes),
        "bilan_evolution")
    # 3. Matrice des transitions observées (changements de code OCS GE)
    mat = defaultdict(lambda: [0.0, 0.0])
    for m in modif:
        if m["effet"] != "reclassement_rpg":
            k = (m["groupe"] or "Eau", m["n_groupe"] or "Eau", m["effet"])
            mat[k][0] += m["surf_ha"]
            mat[k][1] += m["delta_tc"]
    ecrire(ajouter(couche_memoire("matrice_transitions", [
        ("groupe_2019", QVariant.String), ("groupe_2022", QVariant.String),
        ("effet", QVariant.String), ("surf_ha", QVariant.Double),
        ("delta_tc", QVariant.Double)], None),
        [([a, b, e, round(s, 3), round(d, 2)], None)
         for (a, b, e), (s, d) in sorted(mat.items(), key=lambda x: -x[1][0])]),
        "matrice_transitions")
    # 4. Communes
    com = defaultdict(lambda: defaultdict(float))
    for m in modif:
        com[m["insee"]][m["effet"]] += m["delta_tc"]
        if m["effet"] == "artificialisation":
            com[m["insee"]]["ha_artif"] += m["surf_ha"]
    champs_c = ([("insee", QVariant.String), ("lib_com", QVariant.String),
                 ("surf_ha", QVariant.Double), ("ha_artificialises", QVariant.Double)]
                + [(f"dtc_{c}", QVariant.Double) for c, _ in EFFETS]
                + [("dtc_observe", QVariant.Double), ("dtc_total", QVariant.Double),
                   ("dtc_total_pour_mille", QVariant.Double)])
    lignes = []
    for f in lire("communes").getFeatures():
        c = com.get(f["insee"], {})
        obs = sum(c.get(e, 0) for e, _ in EFFETS if e != "reclassement_rpg")
        tot = obs + c.get("reclassement_rpg", 0)
        s = f.geometry().area() / 10000
        lignes.append(([f["insee"], f["lib_com"], round(s, 1), round(c.get("ha_artif", 0), 2)]
                       + [round(c.get(e, 0), 1) for e, _ in EFFETS]
                       + [round(obs, 1), round(tot, 1), None], f.geometry()))
    # pour mille du stock 2019 de la commune
    stock19 = {r["insee"]: r["stock_2019_tc"] for r in lire("communes_stocks").getFeatures()}
    for attrs, _ in lignes:
        attrs[-1] = round(1000 * attrs[-2] / stock19[attrs[0]], 2) if stock19.get(attrs[0]) else None
    ecrire(ajouter(couche_memoire("communes_evolution", champs_c), lignes), "communes_evolution")
    # 5. Carreaux de 200 m
    ev = couche_memoire("ev", [("effet", QVariant.String), ("dtc_ha", QVariant.Double)])
    ajouter(ev, [([m["effet"], m["delta_tc"] / m["surf_ha"]], m["geom"]) for m in modif])
    inter = processing.run("native:intersection", {
        "INPUT": ev, "OVERLAY": lire("carreaux_200m"), "OVERLAY_FIELDS": ["id_carreau"],
        "OUTPUT": "TEMPORARY_OUTPUT"}, feedback=FB)["OUTPUT"]
    car = defaultdict(lambda: defaultdict(float))
    for f in inter.getFeatures():
        a = f.geometry().area() / 10000
        car[f["id_carreau"]][f["effet"]] += a * f["dtc_ha"]
        if f["effet"] == "artificialisation":
            car[f["id_carreau"]]["ha_artif"] += a
    champs_k = ([("id_carreau", QVariant.String), ("surf_ha", QVariant.Double),
                 ("ha_artificialises", QVariant.Double)]
                + [(f"dtc_{c}", QVariant.Double) for c, _ in EFFETS]
                + [("dtc_observe", QVariant.Double), ("dtc_total", QVariant.Double)])
    lignes = []
    for f in lire("carreaux_200m").getFeatures():
        c = car.get(f["id_carreau"], {})
        obs = sum(c.get(e, 0) for e, _ in EFFETS if e != "reclassement_rpg")
        lignes.append(([f["id_carreau"], f["surf_ha"], round(c.get("ha_artif", 0), 3)]
                       + [round(c.get(e, 0), 2) for e, _ in EFFETS]
                       + [round(obs, 2), round(obs + c.get("reclassement_rpg", 0), 2)],
                       f.geometry()))
    ecrire(ajouter(couche_memoire("carreaux_evolution", champs_k), lignes), "carreaux_evolution")
    return total


def main():
    """Superposition, contrôles, écriture des sorties."""
    morceaux = superposer()
    controle_diff(morceaux)
    tot = ecrire_sorties(morceaux)
    s19 = sum(f["stock_tc"] for f in lire("stocks_2019").getFeatures())
    s22 = sum(f["stock_tc"] for f in lire("stocks_2022").getFeatures())
    print(f"  Contrôle : somme des variations {tot:+.1f} tC ; stock 2022 - stock 2019 "
          f"{s22 - s19:+.1f} tC")


if __name__ == "__main__":
    try:
        main()
    finally:
        APP.exitQgis()
