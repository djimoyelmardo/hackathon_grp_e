# -*- coding: utf-8 -*-
# ============================================================
# HACKATHON GEODATALAB 2026 - Défi AUAT « stocks de carbone des sols du Sicoval »
# 03 - Calcul des stocks de carbone des sols 2019 et 2022 (phases 2 et 3)
#
# Entrée : resultats/carbone_sicoval.gpkg (script 01).
# MÉTHODE DU GROUPE (décision du 02/12/2026, couches de l'équipe dans
#   resultats/sicoval_carb_sols_2019-2022) : LITIERE = False et COMPLEMENTS = False, soit
#   stock = surface x référence ALDO du SOL (0-30 cm) du poste MUSE brut de la commune.
#   La litière forestière est citée dans les limites. ZONES_HORS_PERIMETRE : zone « UBb » de
#   Montgiscard exclue du périmètre des zones AU (décision du groupe).
#   Les surfaces sont celles des géométries (pas d'arrondi avant le calcul du stock).
# Principe (méthode ALDO / MUSE) :
#   1. poste ALDO de chaque polygone OCS GE par la table MUSE (CS x US) ;
#   2. compléments (seulement si COMPLEMENTS = True), par découpage géométrique (native:union) :
#      - prairie permanente ou estive du RPG de l'année sur un poste « cultures »
#        -> prairie (herbacée, ou arbustive si CS2.1.2) ;
#      - zone humide de l'inventaire sur un poste non artificiel -> « zones humides » ;
#      - peupleraie de la BD Forêt sur un poste forêt -> « forêt peupleraie » (étiquette) ;
#   3. stock (tC/ha) = référence sol 0-30 cm de la commune (+ litière des forêts si
#      LITIERE = True) ; eau = 0 ;
#   4. indice MUSE 1-5 : seuils nationaux (45/55/65/75) et seuils de Jenks pondérés
#      par la surface (calculés sur 2022, appliqués aux deux années) ;
#   5. agrégations : carreaux de 200 m, zones AU, communes (avec comparaison ALDO),
#      synthèse par poste.
# Sorties (même GeoPackage) : stocks_2019, stocks_2022, carreaux_200m, zones_au_stocks,
#   communes_stocks, synthese_postes, seuils_indice.
# Unités : tC (tonnes de carbone) ; tCO2e = tC x 44/12.
# Exécution (PowerShell) :
#   & "C:\Program Files\QGIS 3.44.13\bin\python-qgis-ltr.bat" scripts\03_calcul_stocks.py
# ============================================================
# ------------------------------------------------------------
# HISTORIQUE DES VERSIONS (anciennes versions : old/)
#   v1 02/12/2026 : création.
#   v1.1 02/12/2026 : eau exclue des indices MUSE et des seuils de Jenks (indice NULL).
#   v1.2 02/12/2026 : comparaison ALDO corrigée (répartition des surfaces artificielles
#        déduite du classeur) ; noms de colonnes des zones AU sans accents.
#   v2 02/12/2026 : méthode du groupe : options LITIERE et COMPLEMENTS (False), zone UBb de
#        Montgiscard hors périmètre ; colonne aldo_sol_litiere_tc renommée aldo_ref_tc
#        (ALDO ramené au même périmètre que le calcul).
# ------------------------- fin de l'historique ---------------
import os
import sqlite3
import unicodedata
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import outils_carto as oc  # noqa: E402

APP = oc.demarrer_qgis(gui=False)
import processing  # noqa: E402
from qgis.core import (QgsVectorLayer, QgsField, QgsFeature, QgsFields,  # noqa: E402
                       QgsVectorFileWriter, QgsCoordinateTransformContext,
                       QgsProcessingFeedback, QgsSpatialIndex, QgsGeometry)
from qgis.PyQt.QtCore import QVariant  # noqa: E402

GPKG = oc.GPKG
ANNEES = (2019, 2022)
LITIERE = False               # méthode du groupe : sol seul (la litière est une limite)
COMPLEMENTS = False           # méthode du groupe : table MUSE brute (sans RPG, zones humides)
ZONES_HORS_PERIMETRE = {"31381_UBb_3941430"}   # Montgiscard « UBb » : hors périmètre (groupe)
RESERVOIRS = ("sol", "litiere") if LITIERE else ("sol",)
TAILLE_CARREAU = 200          # m
CO2_PAR_C = 44 / 12
SEUILS_NATIONAUX = (45, 55, 65, 75)
FB = QgsProcessingFeedback()
GROUPES = {   # poste ALDO -> grand groupe d'occupation (pour les synthèses)
    "cultures": "Cultures", "prairies zones herbacées": "Prairies",
    "prairies zones arbustives": "Prairies", "prairies zones arborées": "Prairies",
    "forêt feuillu": "Forêts", "forêt conifere": "Forêts", "forêt mixte": "Forêts",
    "forêt peupleraie": "Forêts", "vergers": "Vergers et vignes", "vignes": "Vergers et vignes",
    "zones humides": "Zones humides",
    "sols artificiels imperméabilisés": "Artificiel imperméabilisé",
    "sols artificiels arbustifs": "Artificiel enherbé ou arbustif",
    "sols artificiels arborés et buissonants": "Artificiel arboré", None: "Eau"}


def run(alg, params):
    """Lance un algorithme Processing (sortie temporaire)."""
    params.setdefault("OUTPUT", "TEMPORARY_OUTPUT")
    return processing.run(alg, params, feedback=FB)["OUTPUT"]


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
    err = QgsVectorFileWriter.writeAsVectorFormatV3(lyr, GPKG, QgsCoordinateTransformContext(), opts)
    if err[0] != QgsVectorFileWriter.NoError:
        raise RuntimeError(f"Écriture {nom} : {err}")
    print(f"  -> {nom} : {lyr.featureCount()} entités")


def couche_memoire(nom, champs, geom="Polygon"):
    """Crée une couche mémoire (EPSG:2154) avec les champs [(nom, QVariant), …]."""
    lyr = QgsVectorLayer(f"{geom}?crs=EPSG:2154" if geom else "None", nom, "memory")
    lyr.dataProvider().addAttributes([QgsField(n, t) for n, t in champs])
    lyr.updateFields()
    return lyr


def tables_reference():
    """Lit la table de correspondance et les stocks de référence (sol, litière) par commune."""
    cx = sqlite3.connect(GPKG)
    corres = {(cs, us): p for cs, us, p in
              cx.execute("SELECT code_cs, code_us, poste_aldo FROM corres_ocsge_aldo_muse")}
    refs = defaultdict(lambda: defaultdict(float))
    for insee, poste, res, val in cx.execute(
            "SELECT insee, poste_aldo, reservoir, stock_ref_tc_ha FROM ref_stocks_aldo_communes "
            "WHERE reservoir IN ('sol', 'litiere')"):
        refs[(insee, poste)][res] = val
    return corres, refs, cx


def couche_complements(an):
    """Couche des compléments sans recouvrement : champs rpg, zh, peup (1 ou NULL)."""
    pp = run("native:extractbyexpression", {
        "INPUT": lire(f"rpg_prairies_{an}"),
        "EXPRESSION": "\"type_prairie\" IN ('prairie_permanente', 'estives_landes')"})
    parts = []
    for lyr, champ in ((pp, "rpg"), (lire("zones_humides"), "zh"),
                       (lire("peupleraies_bdforet"), "peup")):
        d = run("native:dissolve", {"INPUT": lyr})
        d = run("native:fieldcalculator", {"INPUT": d, "FIELD_NAME": champ, "FIELD_TYPE": 1,
                                           "FIELD_LENGTH": 1, "FORMULA": "1"})
        d = run("native:retainfields", {"INPUT": d, "FIELDS": [champ]})
        parts.append(d)
    ov = run("native:union", {"INPUT": parts[0], "OVERLAY": parts[1]})
    ov = run("native:union", {"INPUT": ov, "OVERLAY": parts[2]})
    return ov


def poste_final(poste, cs, rpg, zh, peup):
    """Applique les règles de complément validées ; renvoie (poste, complément)."""
    if poste is None:
        return None, "eau"
    if zh and not poste.startswith("sols artificiels"):
        return "zones humides", "zone_humide"
    if rpg and poste == "cultures":
        return ("prairies zones arbustives" if cs == "CS2.1.2" else "prairies zones herbacées",
                "rpg_prairie")
    if peup and poste.startswith("forêt"):
        return "forêt peupleraie", "peupleraie"
    return poste, ""


def indice_national(v):
    """Indice MUSE 1-5 à seuils nationaux (≤45, ]45;55], ]55;65], ]65;75], >75 tC/ha)."""
    return 1 + sum(v > s for s in SEUILS_NATIONAUX)


def jenks_pondere(valeurs_poids, k=5):
    """Seuils naturels de Jenks (Fisher) sur des valeurs pondérées par la surface.
    valeurs_poids : {valeur: poids}. Renvoie les k-1 bornes supérieures des classes 1 à k-1."""
    v = sorted(valeurs_poids)
    w = [valeurs_poids[x] for x in v]
    n = len(v)
    k = min(k, n)

    def sse(i, j):
        sw = sum(w[i:j + 1])
        m = sum(w[t] * v[t] for t in range(i, j + 1)) / sw
        return sum(w[t] * (v[t] - m) ** 2 for t in range(i, j + 1))
    inf = float("inf")
    cout = [[inf] * n for _ in range(k)]
    choix = [[0] * n for _ in range(k)]
    for j in range(n):
        cout[0][j] = sse(0, j)
    for c in range(1, k):
        for j in range(c, n):
            for i in range(c, j + 1):
                val = cout[c - 1][i - 1] + sse(i, j)
                if val < cout[c][j]:
                    cout[c][j], choix[c][j] = val, i
    bornes, j = [], n - 1
    for c in range(k - 1, 0, -1):
        i = choix[c][j]
        bornes.append(v[i - 1])
        j = i - 1
    return sorted(bornes)


def calculer_stocks(an, corres, refs):
    """Stocks par polygone pour une année ; renvoie la couche mémoire."""
    print(f"Stocks {an}")
    ocs = lire(f"ocsge_{an}")
    u = run("native:union", {"INPUT": ocs, "OVERLAY": couche_complements(an)}) if COMPLEMENTS else ocs
    noms = u.fields().names()
    val = lambda f, c: f[c] if c in noms else None   # noqa: E731  (champs absents sans compléments)
    champs = [("insee", QVariant.String), ("code_cs", QVariant.String),
              ("code_us", QVariant.String), ("poste_muse", QVariant.String),
              ("poste", QVariant.String), ("groupe", QVariant.String),
              ("complement", QVariant.String), ("surf_ha", QVariant.Double),
              ("sol_tc_ha", QVariant.Double), ("litiere_tc_ha", QVariant.Double),
              ("stock_tc_ha", QVariant.Double), ("stock_tc", QVariant.Double),
              ("stock_brut_tc", QVariant.Double), ("indice_nat", QVariant.Int)]
    out = couche_memoire(f"stocks_{an}", champs, "MultiPolygon")
    feats = []
    for f in u.getFeatures():
        if not f["CODE_CS"]:
            continue                       # morceau de complément hors OCS GE (hors Sicoval)
        g = f.geometry()
        surf = g.area() / 10000
        if surf <= 0:
            continue
        cs, us, insee = f["CODE_CS"], f["CODE_US"], f["insee"]
        p_muse = corres.get((cs, us))
        poste, compl = poste_final(p_muse, cs, val(f, "rpg") == 1, val(f, "zh") == 1,
                                   val(f, "peup") == 1)
        r = refs[(insee, poste)] if poste else {}
        r_brut = refs[(insee, p_muse)] if p_muse else {}
        sol, lit = r.get("sol", 0.0), (r.get("litiere", 0.0) if LITIERE else 0.0)
        tc_ha = sol + lit
        nf = QgsFeature(out.fields())
        nf.setGeometry(g)
        nf.setAttributes([insee, cs, us, p_muse, poste, GROUPES.get(poste, "Eau"), compl, surf,
                          sol, lit, tc_ha, tc_ha * surf,
                          (r_brut.get("sol", 0.0) + (r_brut.get("litiere", 0.0) if LITIERE else 0.0))
                          * surf,
                          indice_national(tc_ha) if poste else None])
        feats.append(nf)
    out.dataProvider().addFeatures(feats)
    return out


def ajouter_jenks(couches, bornes):
    """Ajoute l'indice MUSE territorialisé (Jenks) à chaque couche de stocks."""
    for lyr in couches:
        lyr.dataProvider().addAttributes([QgsField("indice_jenks", QVariant.Int)])
        lyr.updateFields()
        idx = lyr.fields().indexOf("indice_jenks")
        maj = {f.id(): {idx: (1 + sum(f["stock_tc_ha"] > b for b in bornes)) if f["poste"] else None}
               for f in lyr.getFeatures()}
        lyr.dataProvider().changeAttributeValues(maj)


def carreaux(stocks):
    """Carroyage de 200 m (aligné sur des multiples de 200 m en Lambert-93) découpé par le
    Sicoval ; stock 2019, 2022 et variation par carreau."""
    print("Carroyage 200 m")
    con = lire("contour")
    e = con.extent()
    x0, y0 = (int(e.xMinimum()) // 200) * 200, (int(e.yMinimum()) // 200) * 200
    x1, y1 = (int(e.xMaximum()) // 200 + 1) * 200, (int(e.yMaximum()) // 200 + 1) * 200
    grille = run("native:creategrid", {"TYPE": 2, "EXTENT": f"{x0},{x1},{y0},{y1} [EPSG:2154]",
                                       "HSPACING": TAILLE_CARREAU, "VSPACING": TAILLE_CARREAU,
                                       "CRS": "EPSG:2154"})
    grille = run("native:clip", {"INPUT": grille, "OVERLAY": con})
    grille = run("native:retainfields", {"INPUT": grille, "FIELDS": ["id"]})
    agg = defaultdict(lambda: defaultdict(float))
    for an, lyr in stocks.items():
        inter = run("native:intersection", {"INPUT": lyr, "OVERLAY": grille,
                                            "INPUT_FIELDS": ["stock_tc_ha", "groupe"],
                                            "OVERLAY_FIELDS": ["id"]})
        for f in inter.getFeatures():
            s = f.geometry().area() / 10000
            a = agg[f["id"]]
            a[f"stock_{an}"] += f["stock_tc_ha"] * s
            a[f"surf_{an}"] += s
            if an == 2022:
                a["artif_2022"] += s if str(f["groupe"]).startswith("Artificiel") else 0
    champs = [("id_carreau", QVariant.Int), ("surf_ha", QVariant.Double),
              ("stock_2019_tc", QVariant.Double), ("stock_2022_tc", QVariant.Double),
              ("tc_ha_2019", QVariant.Double), ("tc_ha_2022", QVariant.Double),
              ("var_tc", QVariant.Double), ("part_artif_2022", QVariant.Double)]
    out = couche_memoire("carreaux_200m", champs, "MultiPolygon")
    feats = []
    for f in grille.getFeatures():
        a = agg.get(f["id"])
        if not a:
            continue
        s = a["surf_2022"]
        nf = QgsFeature(out.fields())
        nf.setGeometry(f.geometry())
        nf.setAttributes([int(f["id"]), s, a["stock_2019"], a["stock_2022"],
                          a["stock_2019"] / a["surf_2019"], a["stock_2022"] / s,
                          a["stock_2022"] - a["stock_2019"], a["artif_2022"] / s])
        feats.append(nf)
    out.dataProvider().addFeatures(feats)
    return out


def zones_au(stocks):
    """Bilan carbone par zone AU : surface, stock 2019 / 2022, composition 2022 par groupe."""
    print("Zones AU")
    au = lire("zones_au")
    agg = defaultdict(lambda: defaultdict(float))
    for an, lyr in stocks.items():
        inter = run("native:intersection", {"INPUT": lyr, "OVERLAY": au,
                                            "INPUT_FIELDS": ["stock_tc_ha", "groupe"],
                                            "OVERLAY_FIELDS": ["id_zone"]})
        for f in inter.getFeatures():
            s = f.geometry().area() / 10000
            a = agg[f["id_zone"]]
            a[f"stock_{an}"] += f["stock_tc_ha"] * s
            if an == 2022:
                a["g_" + f["groupe"]] += s
    groupes = sorted(set(GROUPES.values()))
    noms_g = {g: "ha_" + unicodedata.normalize("NFKD", g.lower()).encode("ascii", "ignore")
              .decode().replace(" ", "_") for g in groupes}
    champs = [(n, QVariant.String) for n in ("id_zone", "com_insee", "libelle", "statut",
                                             "typezone")]
    champs += [("surf_ha", QVariant.Double), ("stock_2019_tc", QVariant.Double),
               ("stock_2022_tc", QVariant.Double), ("tc_ha_2022", QVariant.Double),
               ("tco2e_2022", QVariant.Double)]
    champs += [(noms_g[g], QVariant.Double) for g in groupes]
    out = couche_memoire("zones_au_stocks", champs, "MultiPolygon")
    feats = []
    for f in au.getFeatures():
        if f["id_zone"] in ZONES_HORS_PERIMETRE:
            print(f"   zone hors périmètre écartée : {f['id_zone']}")
            continue
        a = agg[f["id_zone"]]
        s = f.geometry().area() / 10000
        nf = QgsFeature(out.fields())
        nf.setGeometry(f.geometry())
        nf.setAttributes([f["id_zone"], f["com_insee"], f["libelle"], f["statut"], f["typezone"],
                          s, a["stock_2019"], a["stock_2022"], a["stock_2022"] / s,
                          a["stock_2022"] * CO2_PAR_C] + [a["g_" + g] for g in groupes])
        feats.append(nf)
    out.dataProvider().addFeatures(feats)
    return out


def communes(stocks, cx):
    """Stocks par commune (2019, 2022) et comparaison avec ALDO 2023 (sol + litière)."""
    print("Communes")
    com = lire("communes")
    agg = defaultdict(lambda: defaultdict(float))
    for an, lyr in stocks.items():
        for f in lyr.getFeatures():
            a = agg[f["insee"]]
            a[f"stock_{an}"] += f["stock_tc"]
            a[f"brut_{an}"] += f["stock_brut_tc"]
            a[f"surf_{an}"] += f["surf_ha"]
    # ALDO : stock sol + litière = somme(surface ALDO du poste x (sol + litière)).
    # Dans le classeur 2023, la surface artificielle TOTALE est répétée dans les colonnes
    # « imperméabilisés » et « arbustifs » ; ALDO la répartit ensuite (vérifié à Ayguesvives :
    # 159,48 ha x 0,8 x 30 = 3 827 tC). La part imperméabilisée est donc déduite des données :
    # part_imp = stock_total_imperméabilisés / (surface x référence sol).
    surf_aldo = defaultdict(dict)
    stock_aldo = defaultdict(dict)
    total_aldo = {}
    for insee, var, val in cx.execute("SELECT insee, variable, valeur FROM aldo_communes_2023"):
        if var.endswith("_surface_ha"):
            surf_aldo[insee][var.replace("_surface_ha", "")] = val
        elif var.endswith("_stock_total_tC"):
            stock_aldo[insee][var.replace("_stock_total_tC", "")] = val
        elif var == "stock_tC":
            total_aldo[insee] = val
    refs = defaultdict(float)
    for insee, poste, res, val in cx.execute("SELECT insee, poste_aldo, reservoir, stock_ref_tc_ha "
                                             "FROM ref_stocks_aldo_communes"):
        if res in RESERVOIRS:              # ALDO ramené au même périmètre que le calcul
            refs[(insee, poste)] += val
    imp, arb = "sols artificiels imperméabilisés", "sols artificiels arbustifs"
    parts_imp = {}
    for i, s in surf_aldo.items():
        s_art = s.get(imp, 0.0)
        part = stock_aldo[i].get(imp, 0.0) / (s_art * refs[(i, imp)]) if s_art else 0.0
        parts_imp[i] = part
        s[imp], s[arb] = s_art * part, s_art * (1 - part)
    print(f"   part imperméabilisée des sols artificiels dans ALDO 2023 : "
          f"{min(parts_imp.values()):.3f} à {max(parts_imp.values()):.3f}")
    champs = [("insee", QVariant.String), ("lib_com", QVariant.String),
              ("surf_ha", QVariant.Double), ("stock_2019_tc", QVariant.Double),
              ("stock_2022_tc", QVariant.Double), ("tc_ha_2022", QVariant.Double),
              ("tco2e_2022", QVariant.Double), ("var_tc", QVariant.Double),
              ("stock_brut_2022_tc", QVariant.Double), ("aldo_ref_tc", QVariant.Double),
              ("aldo_surf_ha", QVariant.Double), ("aldo_total_tc", QVariant.Double),
              ("ecart_aldo_pct", QVariant.Double)]
    out = couche_memoire("communes_stocks", champs, "MultiPolygon")
    feats = []
    for f in com.getFeatures():
        i = f["insee"]
        a = agg[i]
        aldo = sum(s * refs[(i, p)] for p, s in surf_aldo[i].items())
        aldo_s = sum(surf_aldo[i].values())
        nf = QgsFeature(out.fields())
        nf.setGeometry(f.geometry())
        nf.setAttributes([i, f["lib_com"], a["surf_2022"], a["stock_2019"], a["stock_2022"],
                          a["stock_2022"] / a["surf_2022"], a["stock_2022"] * CO2_PAR_C,
                          a["stock_2022"] - a["stock_2019"], a["brut_2022"], aldo, aldo_s,
                          total_aldo.get(i, 0.0),
                          100 * (a["stock_2022"] - aldo) / aldo if aldo else None])
        feats.append(nf)
    out.dataProvider().addFeatures(feats)
    return out


def synthese(stocks):
    """Table de synthèse par année et grand groupe : surface, stock, parts."""
    lignes = []
    for an, lyr in stocks.items():
        s, st = defaultdict(float), defaultdict(float)
        for f in lyr.getFeatures():
            s[f["groupe"]] += f["surf_ha"]
            st[f["groupe"]] += f["stock_tc"]
        ts, tst = sum(s.values()), sum(st.values())
        for g in sorted(s, key=lambda x: -st[x]):
            lignes.append([an, g, s[g], 100 * s[g] / ts, st[g], 100 * st[g] / tst,
                           st[g] / s[g] if s[g] else 0])
        lignes.append([an, "TOTAL", ts, 100.0, tst, 100.0, tst / ts])
    out = couche_memoire("synthese_postes", [
        ("annee", QVariant.Int), ("groupe", QVariant.String), ("surf_ha", QVariant.Double),
        ("part_surf_pct", QVariant.Double), ("stock_tc", QVariant.Double),
        ("part_stock_pct", QVariant.Double), ("tc_ha", QVariant.Double)], geom=None)
    feats = []
    for l in lignes:
        nf = QgsFeature(out.fields())
        nf.setAttributes(l)
        feats.append(nf)
    out.dataProvider().addFeatures(feats)
    for l in lignes:
        print(f"   {l[0]} {l[1]:32s} {l[2]:9.1f} ha {l[3]:5.1f} % | {l[4]:11.0f} tC "
              f"{l[5]:5.1f} % | {l[6]:5.1f} tC/ha")
    return out


def main():
    """Enchaîne calcul des stocks, indices, agrégations et écritures."""
    corres, refs, cx = tables_reference()
    stocks = {an: calculer_stocks(an, corres, refs) for an in ANNEES}
    poids = defaultdict(float)
    for f in stocks[2022].getFeatures():
        if f["poste"]:                    # eau exclue (pas de poste ALDO)
            poids[round(f["stock_tc_ha"], 2)] += f["surf_ha"]
    bornes = jenks_pondere(dict(poids))
    print(f"Seuils de Jenks (2022, pondérés par la surface) : {bornes}")
    ajouter_jenks(stocks.values(), bornes)
    for an, lyr in stocks.items():
        ecrire(lyr, f"stocks_{an}")
    seuils = couche_memoire("seuils_indice", [("methode", QVariant.String),
                                              ("classe", QVariant.Int),
                                              ("borne_sup_tc_ha", QVariant.Double)], geom=None)
    fs = []
    for meth, b in (("national", SEUILS_NATIONAUX), ("jenks_2022", bornes)):
        for c, v in enumerate(b, 1):
            nf = QgsFeature(seuils.fields())
            nf.setAttributes([meth, c, float(v)])
            fs.append(nf)
    seuils.dataProvider().addFeatures(fs)
    ecrire(seuils, "seuils_indice")
    ecrire(synthese(stocks), "synthese_postes")
    ecrire(carreaux(stocks), "carreaux_200m")
    ecrire(zones_au(stocks), "zones_au_stocks")
    ecrire(communes(stocks, cx), "communes_stocks")


if __name__ == "__main__":
    try:
        main()
    finally:
        APP.exitQgis()
