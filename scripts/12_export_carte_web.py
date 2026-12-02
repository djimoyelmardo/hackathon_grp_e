# -*- coding: utf-8 -*-
# ============================================================
# HACKATHON GEODATALAB 2026 - Défi AUAT « stocks de carbone des sols du Sicoval »
# 12 - Phase 6 : données de la carte web MapLibre et du tableau de bord intégré
#
# Entrée : resultats/carbone_sicoval.gpkg (scripts 03, 07, 09) ; couche de l'équipe
#   resultats/sicoval_carb_sols_2019-2022/dens_moy_2022.gpkg (densité moyenne 2022 par commune) ;
#   cartes/fiches/*.png et *.pdf (script 10), copiées dans web/fiches/ (image allégée en JPG).
# Principe : les couches sont exportées en GeoJSON WGS84 (EPSG:4326, diffusion web
#   uniquement ; tous les calculs restent en Lambert-93) et écrites dans un fichier
#   JavaScript (window.DONNEES = ...) chargé par <script> : la page fonctionne aussi en
#   double-clic (file://), où fetch() est interdit. Simplification en Lambert-93 avant
#   reprojection : communes 10 m, zones AU et morceaux modifiés 1 m.
#   Le bilan d'une zone AU est linéaire en fonction du taux t d'imperméabilisation :
#   bilan(t) = (1 - t) x b0 + t x b100. Seuls b0 (tout en espaces verts) et b100 (tout
#   imperméabilisé) sont exportés ; la page calcule le reste.
# Fiches : seules celles dont la date est postérieure au script 09 (donc calculées avec la
#   méthode du groupe) sont liées ; les anciennes sont ignorées.
# Sorties : web/donnees_carte.js ; web/index.html (copie de web/modele_application.html).
#   Argument « apercu » : web/donnees_apercu.js et web/apercu.html, sans toucher au site.
# Exécution (PowerShell) :
#   & "C:\Program Files\QGIS 3.44.13\bin\python-qgis-ltr.bat" scripts\12_export_carte_web.py
# ============================================================
# ------------------------------------------------------------
# HISTORIQUE DES VERSIONS (anciennes versions : old/)
#   v1 02/12/2026 : création.
#   v2 02/12/2026 : fiches PDF copiées dans web/fiches et propriété « pdf » des zones.
#   v3 02/12/2026 : méthode du groupe (sol seul, taux = part imperméabilisée), densité communale
#        de l'équipe, part de l'artificialisation observée en zone AU, aperçu, fiches filtrées.
# ------------------------- fin de l'historique ---------------
import json
import os
import shutil
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import outils_carto as oc  # noqa: E402

APP = oc.demarrer_qgis(gui=False)
from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform,  # noqa: E402
                       QgsGeometry, QgsProject)
from qgis.PyQt.QtGui import QImage  # noqa: E402

WEB = os.path.join(oc.RACINE, "web")
SORTIE_JS = os.path.join(WEB, "donnees_carte.js")
MODELE = os.path.join(WEB, "modele_application.html")
FICHES_PDF = os.path.join(oc.DOSSIER_FIG, "fiches")
SORTIE_HTML = os.path.join(WEB, "index.html")
if "apercu" in sys.argv:
    SORTIE_JS = os.path.join(WEB, "donnees_apercu.js")
    SORTIE_HTML = os.path.join(WEB, "apercu.html")
DENSITES = os.path.join(oc.RACINE, r"resultats\sicoval_carb_sols_2019-2022\dens_moy_2022.gpkg")
SCRIPT_SCENARIOS = os.path.join(oc.RACINE, r"scripts\09_scenarios_2031.py")
TOL_COMMUNES = 10.0
TOL_FIN = 1.0
DECIMALES = 6
TR = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:2154"),
                            QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance())


def r(v, d=1):
    """Arrondi tolérant aux valeurs nulles."""
    return None if v is None else round(v, d)


def geojson(geom, tol):
    """Géométrie Lambert-93 -> dictionnaire GeoJSON WGS84 (simplifiée, arrondie)."""
    g = geom.simplify(tol) if tol else geom
    if g.isEmpty():
        g = geom
    g = type(geom)(g)
    g.transform(TR)
    d = json.loads(g.asJson(DECIMALES))
    return d


def entite(geom, props, tol):
    """Entité GeoJSON."""
    return {"type": "Feature", "geometry": geojson(geom, tol), "properties": props}


def collection(entites):
    """FeatureCollection GeoJSON."""
    return {"type": "FeatureCollection", "features": entites}


def fiche_web(id_zone):
    """Copie la fiche à jour d'une zone dans web/fiches ; chemins relatifs (image, PDF) ou None."""
    liens = []
    for src, ext in ((".png", ".jpg"), (".pdf", ".pdf")):
        source = os.path.join(FICHES_PDF, f"fiche_{id_zone}{src}")
        if not os.path.exists(source) or os.path.getmtime(source) < os.path.getmtime(SCRIPT_SCENARIOS):
            liens.append(None)
            continue
        cible = os.path.join(WEB, "fiches", f"fiche_{id_zone}{ext}")
        if ext == ".jpg":
            QImage(source).scaledToWidth(1400, 1).save(cible, "JPG", 82)
        else:
            shutil.copyfile(source, cible)
        liens.append(f"fiches/fiche_{id_zone}{ext}")
    return liens


def artificialisation_en_zone_au():
    """Surface (ha) et variation (tC) de l'artificialisation 2019-2022 située en zone AUc."""
    zones = QgsGeometry.unaryUnion([f.geometry() for f in oc.couche("zones_au_scenarios").getFeatures()
                                    if "variante" not in f["statut"]])
    ha = tc = 0.0
    for f in oc.couche("evolution_2019_2022").getFeatures():
        g = f.geometry()
        if f["effet"] == "artificialisation" and g.intersects(zones):
            a = g.intersection(zones).area()
            ha += a / 1e4
            tc += f["delta_tc"] * a / g.area()
    return {"ha": r(ha, 1), "dtc": r(tc)}


def main():
    """Assemble les couches et les indicateurs, écrit donnees_carte.js et index.html."""
    cx = sqlite3.connect(oc.GPKG)
    D = {}
    contour = next(oc.couche("contour").getFeatures()).geometry()
    D["contour"] = collection([entite(contour, {}, 10)])
    bb = contour.boundingBox()
    coins = [TR.transform(bb.xMinimum(), bb.yMinimum()), TR.transform(bb.xMaximum(), bb.yMaximum())]
    D["emprise"] = [[round(coins[0].x(), 4), round(coins[0].y(), 4)], [round(coins[1].x(), 4), round(coins[1].y(), 4)]]

    # Indicateurs du Sicoval
    s19, s22, surf, aldo = cx.execute("SELECT SUM(stock_2019_tc), SUM(stock_2022_tc), SUM(surf_ha), "
                                      "SUM(aldo_ref_tc) FROM communes_stocks").fetchone()
    D["sicoval"] = {"stock_2019": round(s19), "stock_2022": round(s22), "surf_ha": round(surf, 1),
                    "tc_ha": round(s22 / surf, 1), "aldo": round(aldo)}
    D["evolution"] = [{"effet": e, "lib": l, "ha": r(s), "dtc": r(d)} for e, l, s, d in cx.execute(
        "SELECT effet, libelle, surf_ha, delta_tc FROM bilan_evolution")]
    D["postes"] = [{"groupe": g, "ha": r(s), "tc": round(t)} for g, s, t in cx.execute(
        "SELECT groupe, SUM(surf_ha), SUM(stock_tc) FROM stocks_2022 GROUP BY groupe ORDER BY 3 DESC")]
    D["bilan"] = [{"per": p, "taux": t, "b": r(b, 2)} for p, t, b in cx.execute(
        "SELECT perimetre, taux, bilan_tc FROM bilan_scenarios")]
    D["artif_au"] = artificialisation_en_zone_au()

    # Communes
    ev = {row[0]: row[1:] for row in cx.execute(
        "SELECT insee, dtc_observe, ha_artificialises, dtc_artificialisation, "
        "dtc_evolution_artificiel, dtc_autre_changement, dtc_renaturation FROM communes_evolution")}
    st = {row[0]: row[1:] for row in cx.execute(
        "SELECT insee, stock_2019_tc, stock_2022_tc, surf_ha, aldo_ref_tc FROM communes_stocks")}
    cd = sqlite3.connect(DENSITES)
    dens = dict(cd.execute("SELECT insee, dens_moy_2022 FROM dens_moy_2022"))
    cd.close()
    ecart = max(abs(dens[i] - v[1] / v[2]) for i, v in st.items())
    print(f"  Densité 2022 : écart maximal entre la couche de l'équipe et nos stocks {ecart:.3f} tC/ha")
    com = []
    for f in oc.couche("communes").getFeatures():
        i = f["insee"]
        s, e = st[i], ev.get(i, (0,) * 6)
        com.append(entite(f.geometry(), {
            "insee": i, "nom": f["lib_com"], "surf": r(s[2]), "s19": r(s[0]), "s22": r(s[1]),
            "d19": r(s[0] / s[2], 2), "tcha": r(dens[i], 2), "aldo": r(s[3]), "obs": r(e[0]),
            "artif": r(e[1], 2), "artificialisation": r(e[2]), "evolution_artificiel": r(e[3]),
            "autre_changement": r(e[4]), "renaturation": r(e[5])}, TOL_COMMUNES))
    D["communes"] = collection(com)

    # Carreaux de 200 m (id texte dans carreaux_evolution, entier dans carreaux_200m)
    var = {int(i): v for i, v in cx.execute("SELECT id_carreau, dtc_observe FROM carreaux_evolution")}
    D["carreaux"] = collection([entite(f.geometry(), {"s": r(f["tc_ha_2022"]), "v": r(var.get(int(f["id_carreau"]), 0))}, 0)
                                for f in oc.couche("carreaux_200m").getFeatures()])

    # Morceaux modifiés entre 2019 et 2022
    D["changements"] = collection([entite(f.geometry(), {
        "e": f["effet"], "g19": f["groupe_2019"], "g22": f["groupe_2022"], "ha": r(f["surf_ha"], 2),
        "d": r(f["delta_tc"], 1)}, TOL_FIN) for f in oc.couche("evolution_2019_2022").getFeatures()])

    # Zones AU
    zon, pts = [], []
    for f in oc.couche("zones_au_scenarios").getFeatures():
        ha, tc = f["ha_non_artif"], f["stock_non_artif_tc"]
        fiche, pdf = fiche_web(f["id_zone"])
        p = {"id": f["id_zone"], "insee": f["com_insee"], "com": f["lib_com"], "lib": f["libelle"],
             "statut": f["statut"], "surf": r(f["surf_ha"], 2), "art": r(ha, 3),
             "deja": r(f["ha_deja_artif"], 2), "bois": r(f["ha_forets"], 3),
             "tcb": r(f["stock_forets_tc"], 2), "s19": r(f["stock_2019_tc"]),
             "s22": r(f["stock_2022_tc"]), "tcha": r(f["tc_ha_2022"]), "na": r(tc, 2),
             "vi": f["v_imp"], "vv": f["v_vert"], "b0": r(ha * f["v_vert"] - tc, 2),
             "b100": r(ha * f["v_imp"] - tc, 2), "fiche": fiche, "pdf": pdf}
        zon.append(entite(f.geometry(), p, TOL_FIN))
        pts.append(entite(f.geometry().pointOnSurface(), dict(p), 0))
    D["zones"] = collection(zon)
    D["zones_points"] = collection(pts)
    cx.close()

    js = "window.DONNEES = " + json.dumps(D, ensure_ascii=False, separators=(",", ":")) + ";\n"
    with open(SORTIE_JS, "w", encoding="utf-8") as fs:
        fs.write(js)
    with open(MODELE, encoding="utf-8") as fs:
        page = fs.read()
    with open(SORTIE_HTML, "w", encoding="utf-8", newline="\n") as fs:
        fs.write(page.replace("donnees_carte.js", os.path.basename(SORTIE_JS)))
    print(f"  {sum(1 for z in zon if z['properties']['fiche'])} fiches à jour liées")
    print(f"  -> {SORTIE_JS} ({len(js) / 1024:.0f} Ko) ; {SORTIE_HTML}")
    for k in ("communes", "carreaux", "changements", "zones"):
        print(f"     {k} : {len(D[k]['features'])} entités, "
              f"{len(json.dumps(D[k], separators=(',', ':'))) / 1024:.0f} Ko")


if __name__ == "__main__":
    try:
        main()
    finally:
        APP.exitQgis()
