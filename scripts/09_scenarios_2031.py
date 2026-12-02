# -*- coding: utf-8 -*-
# ============================================================
# HACKATHON GEODATALAB 2026 - Défi AUAT « stocks de carbone des sols du Sicoval »
# 09 - Phase 5 : scénarios 2031 d'artificialisation des zones à urbaniser
#
# Entrée : resultats/carbone_sicoval.gpkg (stocks_2022, zones_au_stocks, communes,
#          ref_stocks_aldo_communes) ; contrôle avec la couche de l'équipe
#          resultats/ZONES_AU_SICOVAL_CARBONE/scenarios_zones_AU.gpkg.
# Principe (MÉTHODE DU GROUPE, décision du 02/12/2026) :
#   - toute la surface NON ARTIFICIALISÉE d'une zone AU (2022) est artificialisée en 2031 ;
#   - le taux t (50, 70, 100 %) est la part IMPERMÉABILISÉE de cette surface ; le reste est
#     partagé à parts égales entre sols artificiels arbustifs et sols artificiels arborés ;
#   - stock 2031 = ha x [t x v_imp + (1 - t) x (v_arbu + v_arbo) / 2], références ALDO du sol
#     de la commune ; bilan = stock 2031 - stock 2022 (négatif = perte) ;
#   - le bilan est décomposé : perte sur la part imperméabilisée, gain POTENTIEL sur les
#     espaces verts (à l'équilibre, après des décennies) ;
#   - seuil : taux d'imperméabilisation au-delà duquel le bilan devient négatif.
#   Les surfaces déjà artificialisées et l'eau ne changent pas.
# Sorties (GeoPackage) : zones_au_scenarios, scenarios_taux, bilan_scenarios,
#   communes_scenarios, parametres_scenarios.
# Exécution (PowerShell) :
#   & "C:\Program Files\QGIS 3.44.13\bin\python-qgis-ltr.bat" scripts\09_scenarios_2031.py
# ============================================================
# ------------------------------------------------------------
# HISTORIQUE DES VERSIONS (anciennes versions : old/)
#   v1 02/12/2026 : création (taux = part urbanisée, mélange observé, trois hypothèses).
#   v2 02/12/2026 : méthode du groupe (taux = part imperméabilisée, reste 50/50 arbustif et
#        arboré) ; indicateurs pour les élus ; contrôle avec la couche de l'équipe.
#        Les scripts 10 (fiches) et 11 (ancien tableau de bord) attendent encore les
#        colonnes de la v1.
# ------------------------- fin de l'historique ---------------
import os
import sqlite3
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import outils_carto as oc  # noqa: E402

APP = oc.demarrer_qgis(gui=False)
import processing  # noqa: E402
from qgis.core import (QgsVectorLayer, QgsField, QgsFeature, QgsVectorFileWriter,  # noqa: E402
                       QgsCoordinateTransformContext, QgsProcessingFeedback, QgsGeometry)
from qgis.PyQt.QtCore import QVariant  # noqa: E402

GPKG = oc.GPKG
GPKG_EQUIPE = os.path.join(oc.RACINE, r"resultats\ZONES_AU_SICOVAL_CARBONE\scenarios_zones_AU.gpkg")
TAUX_PRINCIPAUX = (50, 70, 100)
TAUX_REGLABLES = tuple(range(0, 101, 10))
IMP = "sols artificiels imperméabilisés"
ARBU = "sols artificiels arbustifs"
ARBO = "sols artificiels arborés et buissonants"
VARIANTE = "variante_U_servitude_projet"
C_CO2 = 44 / 12
FB = QgsProcessingFeedback()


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


def couche(nom, champs, lignes, geom=True):
    """Couche mémoire remplie : champs [(nom, type)], lignes [(attributs, géométrie)]."""
    lyr = QgsVectorLayer("MultiPolygon?crs=EPSG:2154" if geom else "None", nom, "memory")
    lyr.dataProvider().addAttributes([QgsField(n, t) for n, t in champs])
    lyr.updateFields()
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


def references(cx):
    """Référence sol (tC/ha) des trois postes artificiels, par commune."""
    ref = defaultdict(dict)
    for insee, poste, v in cx.execute(
            "SELECT insee, poste_aldo, stock_ref_tc_ha FROM ref_stocks_aldo_communes "
            "WHERE reservoir = 'sol' AND poste_aldo LIKE 'sols artificiels%'"):
        ref[insee][poste] = v
    return ref


def non_artificialise():
    """Par zone AU : surface, stock et surface boisée des sols non artificialisés en 2022."""
    res = processing.run("native:intersection", {
        "INPUT": lire("stocks_2022"), "OVERLAY": lire("zones_au_stocks"),
        "INPUT_FIELDS": ["groupe", "stock_tc_ha"], "OVERLAY_FIELDS": ["id_zone"],
        "OUTPUT": "TEMPORARY_OUTPUT"}, feedback=FB)["OUTPUT"]
    z = defaultdict(lambda: {"ha": 0.0, "tc": 0.0, "bois": 0.0, "tc_bois": 0.0, "deja": 0.0})
    for f in res.getFeatures():
        ha, g = f.geometry().area() / 10000, f["groupe"]
        a = z[f["id_zone"]]
        if g.startswith("Artificiel"):
            a["deja"] += ha
        elif g != "Eau":
            a["ha"] += ha
            a["tc"] += ha * (f["stock_tc_ha"] or 0)
            if g == "Forêts":
                a["bois"] += ha
                a["tc_bois"] += ha * (f["stock_tc_ha"] or 0)
    return z


def scenario(ha, tc, v_imp, v_vert, t):
    """(perte sur l'imperméabilisé, gain potentiel des espaces verts), en tC, au taux t (0 à 1).
    Les surfaces sont prises au prorata de l'occupation de la zone."""
    return t * (ha * v_imp - tc), (1 - t) * (ha * v_vert - tc)


def bilan_zone(z, x):
    """Bilan net d'une zone (tC, négatif = perte) au taux x (%)."""
    return sum(scenario(z["ha"], z["tc"], z["v_imp"], z["v_vert"], x / 100))


def seuil(ha, tc, v_imp, v_vert):
    """Taux d'imperméabilisation (%) où le bilan s'annule ; 0 = perte à tous les taux."""
    if ha <= 0:
        return None
    return 100 * min(1.0, max(0.0, (ha * v_vert - tc) / (ha * (v_vert - v_imp))))


def controler(zones):
    """Compare les bilans par zone à ceux de la couche de l'équipe (jointure par gid)."""
    cx = sqlite3.connect(GPKG_EQUIPE)
    eq = {str(g): v for g, *v in cx.execute("SELECT gid, surf_non_artif_ha, stock_non_artif_tc, "
                                            "delta_s50_tc, delta_s70_tc, delta_s100_tc "
                                            "FROM scenarios_par_zone_au")}
    cx.close()
    ec, n = [0.0] * 5, 0
    for z in zones:
        v = eq.get(z["id"].split("_")[-1])
        if v is None or z["statut"] == VARIANTE:
            continue
        n += 1
        nous = [z["ha"], z["tc"]] + [bilan_zone(z, x) for x in TAUX_PRINCIPAUX]
        ec = [max(e, abs(a - (b or 0))) for e, a, b in zip(ec, nous, v)]
    print(f"  Contrôle avec la couche de l'équipe ({n} zones), écarts maximaux par zone : "
          f"surface {ec[0]:.3f} ha, stock {ec[1]:.2f} tC, bilans {ec[2]:.2f} / {ec[3]:.2f} / "
          f"{ec[4]:.2f} tC (50 / 70 / 100 %)")


def main():
    """Calcul des scénarios et écriture des sorties."""
    cx = sqlite3.connect(GPKG)
    ref = references(cx)
    nom_com = dict(cx.execute("SELECT insee, lib_com FROM communes"))
    stock22_com = dict(cx.execute("SELECT insee, stock_2022_tc FROM communes_stocks"))
    cx.close()
    stock22 = sum(stock22_com.values())
    na = non_artificialise()
    reel, txt = QVariant.Double, QVariant.String

    # 1. Zones
    zones, lignes_z, lignes_t = [], [], []
    for f in lire("zones_au_stocks").getFeatures():
        if f["statut"] == "artefact_geometrie":
            continue
        r, a = ref[f["com_insee"]], na[f["id_zone"]]
        z = {"id": f["id_zone"], "insee": f["com_insee"], "statut": f["statut"], "ha": a["ha"],
             "tc": a["tc"], "bois": a["bois"], "v_imp": r[IMP], "v_vert": (r[ARBU] + r[ARBO]) / 2}
        z["seuil"] = seuil(z["ha"], z["tc"], z["v_imp"], z["v_vert"])
        zones.append(z)
        attrs = [z["id"], z["insee"], nom_com.get(z["insee"]), f["libelle"], z["statut"],
                 f["surf_ha"], z["ha"], a["deja"], z["bois"], a["tc_bois"], f["stock_2019_tc"],
                 f["stock_2022_tc"], f["tc_ha_2022"],
                 z["tc"], z["v_imp"], z["v_vert"], z["seuil"]]
        for x in TAUX_PRINCIPAUX:
            d = bilan_zone(z, x)
            attrs += [z["ha"] * x / 100, d, 100 * d / z["tc"] if z["tc"] else None,
                      f["stock_2022_tc"] + d]
        lignes_z.append((attrs, f.geometry()))
        for x in TAUX_REGLABLES:
            p, g = scenario(z["ha"], z["tc"], z["v_imp"], z["v_vert"], x / 100)
            lignes_t.append(([z["id"], z["insee"], z["statut"], x, z["ha"] * x / 100,
                              z["ha"] * (1 - x / 100), p, g, p + g], None))
    champs = ([(n, txt) for n in ("id_zone", "com_insee", "lib_com", "libelle", "statut")]
              + [(n, reel) for n in ("surf_ha", "ha_non_artif", "ha_deja_artif", "ha_forets",
                                     "stock_forets_tc", "stock_2019_tc",
                                     "stock_2022_tc", "tc_ha_2022", "stock_non_artif_tc", "v_imp",
                                     "v_vert", "seuil_imp_pct")]
              + [(n.format(x), reel) for x in TAUX_PRINCIPAUX
                 for n in ("ha_imp_{}", "bilan_{}_tc", "bilan_{}_pct", "stock_2031_{}_tc")])
    ecrire(couche("zones_au_scenarios", champs, lignes_z), "zones_au_scenarios")
    ecrire(couche("scenarios_taux", [
        ("id_zone", txt), ("com_insee", txt), ("statut", txt), ("taux", QVariant.Int),
        ("ha_impermeabilises", reel), ("ha_espaces_verts", reel), ("perte_imp_tc", reel),
        ("gain_vert_tc", reel), ("bilan_tc", reel)], lignes_t, geom=False), "scenarios_taux")
    controler(zones)

    # 2. Bilan par périmètre et par taux
    perimetres = [("auc", "59 zones AUc", lambda s: s != VARIANTE),
                  ("auc_hors_fermees", "AUc hors zones fermées d'après le règlement",
                   lambda s: s not in (VARIANTE, "fermee_selon_reglement")),
                  ("variante_zone_u", "Zone U « AU » de Vieille-Toulouse (variante)",
                   lambda s: s == VARIANTE)]
    lignes_b = []
    for code, lib, filtre in perimetres:
        zs = [z for z in zones if filtre(z["statut"])]
        ha, tc = sum(z["ha"] for z in zs), sum(z["tc"] for z in zs)
        bilan = {}
        for x in TAUX_REGLABLES:
            sc = [scenario(z["ha"], z["tc"], z["v_imp"], z["v_vert"], x / 100) for z in zs]
            bilan[x] = (sum(s[0] for s in sc), sum(s[1] for s in sc))
        b0, b100 = sum(bilan[0]), sum(bilan[100])
        s_glob = 100 * min(1.0, max(0.0, b0 / (b0 - b100)))      # bilan linéaire en t
        print(f"   {lib} : {len(zs)} zones, {ha:.1f} ha non artificialisés, {tc:.0f} tC ; "
              f"seuil {s_glob:.1f} % ; bois {sum(z['bois'] for z in zs):.1f} ha ; "
              f"{sum(z['seuil'] == 0 for z in zs)} zones perdantes à tous les taux")
        for x in TAUX_REGLABLES:
            p, g = bilan[x]
            nb = sum(bilan_zone(z, x) < 0 for z in zs)
            lignes_b.append(([code, lib, len(zs), x, ha, tc, ha * x / 100, ha * (1 - x / 100), p, g,
                              p + g, 100 * (p + g) / tc, (p + g) * C_CO2, nb, s_glob,
                              stock22 + p + g], None))
            if x in TAUX_PRINCIPAUX:
                print(f"     {x:3d} % : {ha * x / 100:6.1f} ha imperméabilisés ; perte {p:+7.0f}, "
                      f"gain potentiel {g:+6.0f}, bilan {p + g:+7.0f} tC ({100 * (p + g) / tc:+.1f} %), "
                      f"{(p + g) * C_CO2:+7.0f} tCO2e ; {nb} zones en perte")
    ecrire(couche("bilan_scenarios", [
        ("perimetre", txt), ("libelle", txt), ("nb_zones", QVariant.Int), ("taux", QVariant.Int),
        ("ha_non_artif", reel), ("stock_non_artif_tc", reel), ("ha_impermeabilises", reel),
        ("ha_espaces_verts", reel), ("perte_imp_tc", reel), ("gain_vert_tc", reel),
        ("bilan_tc", reel), ("bilan_pct", reel), ("bilan_tco2e", reel),
        ("nb_zones_perte", QVariant.Int), ("seuil_imp_pct", reel), ("stock_2031_sicoval_tc", reel)],
        lignes_b, geom=False), "bilan_scenarios")

    # 3. Communes (59 AUc)
    com = defaultdict(lambda: defaultdict(float))
    for z in zones:
        if z["statut"] == VARIANTE:
            continue
        c = com[z["insee"]]
        c["nb"] += 1
        c["ha"] += z["ha"]
        c["tc"] += z["tc"]
        for x in TAUX_PRINCIPAUX:
            c[x] += bilan_zone(z, x)
    lignes_c = []
    for f in lire("communes").getFeatures():
        c, s = com[f["insee"]], stock22_com[f["insee"]]
        lignes_c.append(([f["insee"], f["lib_com"], int(c["nb"]), c["ha"], c["tc"], s]
                         + [c[x] for x in TAUX_PRINCIPAUX], f.geometry()))
    ecrire(couche("communes_scenarios", [
        ("insee", txt), ("lib_com", txt), ("nb_zones_auc", QVariant.Int), ("ha_non_artif", reel),
        ("stock_non_artif_tc", reel), ("stock_2022_tc", reel)]
        + [(f"bilan_{x}_tc", reel) for x in TAUX_PRINCIPAUX], lignes_c), "communes_scenarios")

    # 4. Paramètres (traçabilité)
    params = [("taux", "50, 70, 100",
               "% imperméabilisé de la surface non artificialisée des zones AU"),
              ("reste", "50/50", "% arbustif / arboré de la surface non imperméabilisée"),
              ("reservoir", "sol 0-30 cm", "Références ALDO de la commune, sans litière"),
              ("zone_hors_perimetre", "31381_UBb_3941430",
               "Montgiscard « UBb » (décision du groupe)"),
              ("c_vers_co2", "44/12", "Conversion tC -> tCO2")]
    ecrire(couche("parametres_scenarios", [("parametre", txt), ("valeur", txt), ("commentaire", txt)],
                  [(list(p), None) for p in params], geom=False), "parametres_scenarios")


if __name__ == "__main__":
    try:
        main()
    finally:
        APP.exitQgis()
