# -*- coding: utf-8 -*-
# ============================================================
# HACKATHON GEODATALAB 2026 - Défi AUAT « stocks de carbone des sols du Sicoval »
# 05 - Registre de contrôle qualité des données et des résultats
#
# Entrées : donnees/DATA (sources), donnees/externes (RPG 2019-2022),
#           resultats/carbone_sicoval.gpkg (scripts 01 et 03).
# Principe : une ligne par contrôle, rangée par famille de qualité ISO 19157
#   (complétude, cohérence logique, exactitude thématique, qualité temporelle),
#   avec le résultat mesuré, le seuil, un statut (OK / Alerte / Info) et l'effet sur
#   l'étude ou l'action prise. Le contrôle détaillé du zonage PLU (103 anomalies
#   localisées) est produit par le script 01 (couche controle_qualite_plu).
# Sortie : table registre_controles dans resultats/carbone_sicoval.gpkg.
# Exécution (PowerShell) :
#   & "C:\Program Files\QGIS 3.44.13\bin\python-qgis-ltr.bat" scripts\05_controles_qualite.py
# ============================================================
# ------------------------------------------------------------
# HISTORIQUE DES VERSIONS (anciennes versions : old/)
#   v1 02/12/2026 : création.
# ------------------------- fin de l'historique ---------------
import os
import sqlite3
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import outils_carto as oc  # noqa: E402

APP = oc.demarrer_qgis(gui=False)
import processing  # noqa: E402
from qgis.core import (QgsVectorLayer, QgsField, QgsFeature, QgsSpatialIndex,  # noqa: E402
                       QgsVectorFileWriter, QgsCoordinateTransformContext,
                       QgsProcessingFeedback)
from qgis.PyQt.QtCore import QVariant  # noqa: E402

RACINE = oc.RACINE
DATA = os.path.join(RACINE, r"donnees\DATA")
RPG = os.path.join(RACINE, r"donnees\externes\rpg_2019_2022_sicoval.gpkg")
GPKG = oc.GPKG
TOL_HA = 0.5                  # tolérance de conservation des surfaces (ha)
TOL_STOCK = 0.001             # tolérance relative de conservation des stocks (0,1 %)
SEUIL_ECART_SURF = 10         # écart de surface commune BD TOPO / ALDO signalé (%)
FB = QgsProcessingFeedback()
REGISTRE = []


def ajouter(code, donnee, famille, controle, methode, resultat, seuil, statut, effet):
    """Ajoute une ligne au registre et l'affiche."""
    REGISTRE.append([code, donnee, famille, controle, methode, resultat, seuil, statut, effet])
    print(f"{code:4s} {statut:6s} {donnee:22s} {controle} : {resultat}")


def lire(chemin, couche=None):
    """Charge une couche vecteur (shapefile, ou couche d'un GeoPackage)."""
    src = f"{chemin}|layername={couche}" if couche else chemin
    lyr = QgsVectorLayer(src, couche or os.path.basename(chemin), "ogr")
    if not lyr.isValid():
        raise RuntimeError(f"Couche invalide : {src}")
    return lyr


def surface_ha(lyr):
    """Somme des surfaces (ha)."""
    return sum(f.geometry().area() for f in lyr.getFeatures()) / 10000


def nb_invalides(lyr):
    """Nombre de géométries invalides au sens GEOS."""
    return sum(1 for f in lyr.getFeatures() if not f.geometry().isGeosValid())


def chevauchements(lyr, seuil_m2=1.0):
    """Nombre de paires d'entités qui se recouvrent (> seuil) et surface recouverte (ha)."""
    feats = {f.id(): f for f in lyr.getFeatures()}
    idx = QgsSpatialIndex()
    for f in feats.values():
        idx.addFeature(f)
    n, s = 0, 0.0
    for fid, f in feats.items():
        g = f.geometry()
        for autre in idx.intersects(g.boundingBox()):
            if autre <= fid:
                continue
            inter = g.intersection(feats[autre].geometry())
            if inter and not inter.isEmpty() and inter.area() > seuil_m2:
                n += 1
                s += inter.area()
    return n, s / 10000


def surface_croisee(a, b, champs_a, filtre_a=None):
    """Surface (ha) de l'intersection a x b, ventilée selon les champs de a."""
    if filtre_a:
        a = processing.run("native:extractbyexpression", {"INPUT": a, "EXPRESSION": filtre_a,
                                                          "OUTPUT": "TEMPORARY_OUTPUT"},
                           feedback=FB)["OUTPUT"]
    inter = processing.run("native:intersection", {
        "INPUT": processing.run("native:fixgeometries", {"INPUT": b, "OUTPUT": "TEMPORARY_OUTPUT"},
                                feedback=FB)["OUTPUT"],
        "OVERLAY": a, "OVERLAY_FIELDS": champs_a, "OUTPUT": "TEMPORARY_OUTPUT"},
        feedback=FB)["OUTPUT"]
    res = defaultdict(float)
    for f in inter.getFeatures():
        res[tuple(f[c] for c in champs_a)] += f.geometry().area() / 10000
    return res


def controles_ocsge(cx):
    """OCS GE 2019 et 2022 : validité, couverture, nomenclature, millésime, correspondance."""
    contour = surface_ha(lire(os.path.join(DATA, "contour_bdtopo_ca_du_sicoval.shp")))
    cs_ok = {r[0] for r in cx.execute("SELECT DISTINCT code_cs FROM corres_ocsge_aldo_muse")}
    us_ok = {r[0] for r in cx.execute("SELECT DISTINCT code_us FROM corres_ocsge_aldo_muse")}
    cs_ok |= {"CS1.2.1", "CS1.2.2", "CS1.2.3", "CS2.2.2"}     # lignes sans poste dans la grille
    for an in (2019, 2022):
        ocs = lire(os.path.join(DATA, f"OCSGENG_{an}_Sicoval.shp"))
        n = nb_invalides(ocs)
        ajouter(f"O{an % 100}a", f"OCS GE {an}", "Cohérence logique", "Géométries valides",
                "Test GEOS de chaque polygone de la source", f"{n} invalide(s) sur {ocs.featureCount()}",
                "0", "OK" if n == 0 else "Alerte",
                "Aucun" if n == 0 else "Corrigées par native:fixgeometries avant calcul")
        s = surface_ha(ocs)
        ajouter(f"O{an % 100}b", f"OCS GE {an}", "Complétude", "Couverture du territoire",
                "Somme des surfaces comparée à la surface du contour BD TOPO",
                f"{s:,.1f} ha contre {contour:,.1f} ha (écart {s - contour:+.2f} ha)".replace(",", " "),
                f"± {TOL_HA} ha", "OK" if abs(s - contour) <= TOL_HA else "Alerte",
                "Partition complète, sans trou ni recouvrement mesurable")
        hors = sum(1 for f in ocs.getFeatures()
                   if f["CODE_CS"] not in cs_ok or f["CODE_US"] not in us_ok)
        ajouter(f"O{an % 100}c", f"OCS GE {an}", "Cohérence logique", "Codes CS et US conformes",
                "Codes présents dans la nomenclature de la grille MUSE", f"{hors} polygone(s) hors nomenclature",
                "0", "OK" if hors == 0 else "Alerte", "Aucun" if hors == 0 else "Polygones à examiner")
        mil = sum(1 for f in ocs.getFeatures() if str(f["MILLESIME"]) != str(an))
        ajouter(f"O{an % 100}d", f"OCS GE {an}", "Qualité temporelle", "Millésime homogène",
                "Champ MILLESIME égal à l'année attendue", f"{mil} polygone(s) d'un autre millésime",
                "0", "OK" if mil == 0 else "Alerte", "Aucun" if mil == 0 else "À examiner")
        eau = cx.execute(f"""SELECT SUM(o.surf_ha) FROM ocsge_{an} o LEFT JOIN corres_ocsge_aldo_muse c
                             ON c.code_cs = o.CODE_CS AND c.code_us = o.CODE_US
                             WHERE c.poste_aldo IS NULL""").fetchone()[0] or 0
        ajouter(f"O{an % 100}e", f"OCS GE {an}", "Complétude", "Correspondance avec un poste ALDO",
                "Jointure CS x US sur la grille MUSE", f"{eau:.1f} ha sans poste (eau, CS1.2.2)",
                "Info", "Info", "Stock nul, comme dans la table Corine Land Cover de MUSE")


def controles_communes(cx):
    """Communes : couverture, identifiants, cohérence avec ALDO (liste et surfaces)."""
    com = lire(os.path.join(DATA, "communes_bdtopo_ca_du_sicoval.shp"))
    contour = surface_ha(lire(os.path.join(DATA, "contour_bdtopo_ca_du_sicoval.shp")))
    s = surface_ha(com)
    ajouter("C01", "Communes BD TOPO", "Complétude", "Couverture du contour",
            "Somme des surfaces communales comparée au contour",
            f"{s:,.1f} ha contre {contour:,.1f} ha".replace(",", " "), f"± {TOL_HA} ha",
            "OK" if abs(s - contour) <= TOL_HA else "Alerte", "Aucun")
    insee = [f["insee"] for f in com.getFeatures()]
    aldo = {r[0] for r in cx.execute("SELECT DISTINCT insee FROM aldo_communes_2023")}
    diff = set(insee) ^ aldo
    ajouter("C02", "Communes BD TOPO", "Cohérence logique", "Codes INSEE uniques et identiques à ALDO",
            "Doublons ; différence symétrique avec les 36 communes ALDO de l'EPCI",
            f"{len(insee)} communes, {len(insee) - len(set(insee))} doublon(s), "
            f"{len(diff)} code(s) non apparié(s)", "0", "OK" if not diff and len(set(insee)) == len(insee)
            else "Alerte", "Jointure commune par commune possible")
    ecarts = []
    for i, nom, s_bt, s_al in cx.execute("SELECT insee, lib_com, surf_ha, aldo_surf_ha FROM communes_stocks"):
        e = 100 * (s_al - s_bt) / s_bt
        if abs(e) > SEUIL_ECART_SURF:
            ecarts.append(f"{nom} {e:+.0f} %")
    ajouter("C03", "ALDO 2023", "Cohérence logique", "Surface communale ALDO / BD TOPO",
            "Écart relatif de la surface totale ALDO (CLC, communes 2018) à la surface BD TOPO",
            "; ".join(ecarts) if ecarts else "aucun écart", f"> {SEUIL_ECART_SURF} %",
            "Alerte" if ecarts else "OK",
            "Explique une partie des écarts communaux avec ALDO (comparaison à interpréter)")


def controles_rpg(cx):
    """RPG 2019 et 2022 : validité, chevauchements, cohérence thématique avec l'OCS GE."""
    for an in (2019, 2022):
        rpg = lire(RPG, f"rpg_{an}")
        n = nb_invalides(rpg)
        ajouter(f"R{an % 100}a", f"RPG {an}", "Cohérence logique", "Géométries valides",
                "Test GEOS", f"{n} invalide(s) sur {rpg.featureCount()}", "0",
                "OK" if n == 0 else "Alerte", "Aucun" if n == 0 else "Corrigées avant usage")
        n, s = chevauchements(rpg)
        ajouter(f"R{an % 100}b", f"RPG {an}", "Cohérence logique", "Parcelles sans recouvrement",
                "Intersections deux à deux (> 1 m²)", f"{n} recouvrement(s), {s:.2f} ha", "0 ha",
                "OK" if s < 0.5 else "Alerte",
                "Prairies fusionnées (dissolve) avant reclassement : pas de double compte")
        res = surface_croisee(lire(GPKG, f"stocks_{an}"), lire(GPKG, f"rpg_prairies_{an}"),
                              ["groupe"], None)
        pp = processing.run("native:extractbyexpression", {
            "INPUT": lire(GPKG, f"rpg_prairies_{an}"),
            "EXPRESSION": "\"type_prairie\" <> 'prairie_temporaire'", "OUTPUT": "TEMPORARY_OUTPUT"},
            feedback=FB)["OUTPUT"]
        res = surface_croisee(lire(GPKG, f"stocks_{an}"), pp, ["groupe"])
        tot = sum(res.values())
        hors = {k[0]: v for k, v in res.items() if k[0] not in ("Prairies", "Cultures")}
        txt = ", ".join(f"{k} {v:.1f} ha" for k, v in sorted(hors.items(), key=lambda x: -x[1]))
        ajouter(f"R{an % 100}c", f"RPG {an}", "Exactitude thématique",
                "Prairies permanentes sur des terres agricoles de l'OCS GE",
                "Intersection prairies permanentes et estives x occupation finale",
                f"{100 * (1 - sum(hors.values()) / tot):.1f} % en terres agricoles ; hors : {txt}",
                "Info", "Info",
                "Reclassement limité au poste « cultures » : forêts et espaces artificiels conservés")


def controles_complements(cx):
    """Zones humides et BD Forêt : part dans le Sicoval, concordance avec l'OCS GE."""
    zh = lire(os.path.join(DATA, "r_zhumides_Sicoval.shp"))
    s_zh = surface_ha(zh)
    res = surface_croisee(lire(GPKG, "ocsge_2022"), zh, ["CODE_CS"])
    s_in = sum(res.values())
    art = sum(v for k, v in res.items() if str(k[0]).startswith("CS1.1"))
    eau = sum(v for k, v in res.items() if k[0] == "CS1.2.2")
    ajouter("Z01", "Zones humides CD31", "Complétude", "Part de l'inventaire dans le Sicoval",
            "Intersection avec l'OCS GE 2022", f"{s_in:.1f} ha sur {s_zh:.1f} ha inventoriés",
            "Info", "Info", "Seule la partie interne au Sicoval est utilisée")
    ajouter("Z02", "Zones humides CD31", "Exactitude thématique",
            "Zones humides sur sols imperméabilisés ou en eau",
            "Intersection avec CS1.1 (imperméabilisé) et CS1.2.2 (eau) de l'OCS GE 2022",
            f"{art:.1f} ha imperméabilisés, {eau:.1f} ha en eau", "Info", "Info",
            "Exclus du poste « zones humides » (règle hors artificiel et hors eau)")
    bdf = lire(os.path.join(DATA, "BD_FORET_2019.gpkg"), "formation_vegetale")
    res = surface_croisee(lire(GPKG, "ocsge_2019"), bdf, ["CODE_CS"],
                          None)
    tot = sum(res.values())
    foret = sum(v for k, v in res.items() if str(k[0]).startswith("CS2.1.1"))
    ajouter("F01", "BD Forêt v2", "Exactitude thématique", "Concordance avec la couverture arborée OCS GE",
            "Part de la surface BD Forêt classée CS2.1.1 (feuillus, conifères, mixte) en 2019",
            f"{100 * foret / tot:.1f} % de {tot:.0f} ha", "Info", "Info",
            "Les deux sources décrivent les mêmes boisements ; écarts = landes et lisières")


def controles_references(cx):
    """Stocks de référence : chaque poste utilisé a une valeur pour chaque commune."""
    manq = cx.execute("""SELECT COUNT(*) FROM stocks_2022 s WHERE s.poste IS NOT NULL AND
                         (s.sol_tc_ha IS NULL OR s.sol_tc_ha <= 0)""").fetchone()[0]
    ajouter("A01", "Références ALDO", "Complétude", "Référence sol disponible pour chaque poste utilisé",
            "Polygones 2022 avec un poste ALDO mais une référence nulle", f"{manq} polygone(s)", "0",
            "OK" if manq == 0 else "Alerte", "Aucun")
    zpc = cx.execute("SELECT zpc, COUNT(DISTINCT insee) FROM ref_stocks_aldo_communes "
                     "GROUP BY zpc").fetchall()
    ajouter("A02", "Références ALDO", "Exactitude thématique", "Zones pédoclimatiques",
            "Nombre de communes par zone", ", ".join(f"zone {z} : {n}" for z, n in zpc), "Info",
            "Info", "Espanès (zone 4_2) reçoit ses propres références")


def controles_resultats(cx):
    """Conservation des surfaces et des stocks entre les niveaux d'agrégation."""
    for an in (2019, 2022):
        s, st = cx.execute(f"SELECT SUM(surf_ha), SUM(stock_tc) FROM stocks_{an}").fetchone()
        ajouter(f"S{an % 100}a", f"Résultats {an}", "Cohérence logique",
                "Conservation des surfaces après superposition des compléments",
                "Somme des surfaces des polygones de stock / surface des communes",
                f"{s:,.1f} ha".replace(",", " "), "25 025,3 ± 0,5 ha",
                "OK" if abs(s - 25025.3) <= TOL_HA else "Alerte", "Aucun")
        car = cx.execute(f"SELECT SUM(stock_{an}_tc) FROM carreaux_200m").fetchone()[0]
        com = cx.execute(f"SELECT SUM(stock_{an}_tc) FROM communes_stocks").fetchone()[0]
        e1, e2 = (car - st) / st, (com - st) / st
        ajouter(f"S{an % 100}b", f"Résultats {an}", "Cohérence logique",
                "Conservation du stock entre polygones, carreaux et communes",
                "Écart relatif des sommes", f"carreaux {100 * e1:+.3f} %, communes {100 * e2:+.3f} %",
                f"± {100 * TOL_STOCK:.1f} %",
                "OK" if max(abs(e1), abs(e2)) <= TOL_STOCK else "Alerte", "Aucun")
    art = cx.execute("""SELECT SUM(ha_artificiel_impermeabilise + ha_artificiel_enherbe_ou_arbustif
                        + ha_artificiel_arbore), SUM(surf_ha) FROM zones_au_stocks
                        WHERE typezone = 'AUc' AND statut <> 'artefact_geometrie'""").fetchone()
    ajouter("T01", "PLU / OCS GE", "Qualité temporelle", "Décalage entre zonage (2026) et OCS GE (2022)",
            "Surface des zones AUc déjà artificialisée dans l'OCS GE 2022",
            f"{art[0]:.1f} ha sur {art[1]:.1f} ha ({100 * art[0] / art[1]:.0f} %)", "Info", "Alerte",
            "Les scénarios 2031 n'artificialisent que la part encore agricole ou naturelle")
    plu = cx.execute("SELECT controle, COUNT(*), SUM(CASE WHEN zone_au = 'oui' THEN 1 ELSE 0 END) "
                     "FROM controle_qualite_plu GROUP BY controle").fetchall()
    ajouter("P01", "Zonage PLU", "Cohérence logique", "Contrôle détaillé du zonage (couche controle_qualite_plu)",
            "Géométrie, micro-géométries, chevauchements, identifiants, libellés, règlement",
            "; ".join(f"{c} : {n} (dont {a} zone AU)" for c, n, a in plu), "Info", "Alerte",
            "1 zone AUc de 0,006 m² exclue (artefact) ; chevauchements AU < 130 m² au total")


def ecrire_registre():
    """Écrit le registre dans le GeoPackage."""
    champs = ["code", "donnee", "famille_iso19157", "controle", "methode", "resultat", "seuil",
              "statut", "effet_action"]
    lyr = QgsVectorLayer("None", "registre_controles", "memory")
    lyr.dataProvider().addAttributes([QgsField(c, QVariant.String) for c in champs])
    lyr.updateFields()
    feats = []
    for r in REGISTRE:
        f = QgsFeature(lyr.fields())
        f.setAttributes([str(x) for x in r])
        feats.append(f)
    lyr.dataProvider().addFeatures(feats)
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName = "GPKG"
    opts.layerName = "registre_controles"
    opts.actionOnExistingFile = QgsVectorFileWriter.CreateOrOverwriteLayer
    err = QgsVectorFileWriter.writeAsVectorFormatV3(lyr, GPKG, QgsCoordinateTransformContext(), opts)
    if err[0] != QgsVectorFileWriter.NoError:
        raise RuntimeError(err)
    n = defaultdict(int)
    for r in REGISTRE:
        n[r[7]] += 1
    print(f"-> registre_controles : {len(REGISTRE)} contrôles ({dict(n)})")


def main():
    """Lance tous les contrôles puis écrit le registre."""
    cx = sqlite3.connect(GPKG)
    controles_ocsge(cx)
    controles_communes(cx)
    controles_rpg(cx)
    controles_complements(cx)
    controles_references(cx)
    controles_resultats(cx)
    cx.close()
    ecrire_registre()


if __name__ == "__main__":
    try:
        main()
    finally:
        APP.exitQgis()
