# -*- coding: utf-8 -*-
# ============================================================
# HACKATHON GEODATALAB 2026 - Défi AUAT « stocks de carbone des sols du Sicoval »
# 01 - Préparation des données (phase 1)
#
# Entrées : donnees/DATA (OCS GE 2019/2022, communes, contour, PLU, zones humides,
#           BD Forêt, classeur Tables_corres_OCSGE.xlsx) et donnees/externes
#           (RPG 2019 et 2022 téléchargés par le script 00).
# Principe :
#   - SCR imposé EPSG:2154 (le .prj de l'OCS GE est un WKT ESRI sans code EPSG) ;
#   - géométries corrigées (native:fixgeometries) ;
#   - OCS GE découpée par les communes (champ insee) pour appliquer les stocks de
#     référence ALDO de chaque commune (Espanès est dans une autre zone pédoclimatique) ;
#   - RPG : prairies (groupes 17 estives-landes, 18 prairies permanentes, 19 prairies
#     temporaires) du millésime correspondant à l'OCS GE ;
#   - zones AUc du PLU : code commune par jointure spatiale et statut contrôlé d'après
#     le libellé long (zones « fermées » ou incohérentes signalées, jamais supprimées) ;
#   - tables du classeur ALDO/MUSE mises « en longueur » (une ligne par valeur).
# Sortie : resultats/carbone_sicoval.gpkg (écrasé à chaque exécution).
# Ne modifie aucune donnée source.
# Exécution (PowerShell) :
#   & "C:\Program Files\QGIS 3.44.13\bin\python-qgis-ltr.bat" scripts\01_preparation_donnees.py
# ============================================================
# ------------------------------------------------------------
# HISTORIQUE DES VERSIONS (anciennes versions : old/)
#   v1 02/12/2026 : création.
#   v1.1 02/12/2026 : lecture du réservoir « biomasse_vivante / biomasse_morte » corrigée.
#   v1.2 02/12/2026 : contrôle qualité du zonage PLU (table controle_qualite_plu) ; zones de
#        moins de 1 m² : statut artefact_geometrie (exclues des scénarios).
#   v1.3 02/12/2026 : contrôles « règlement absent » et « chapitre du règlement incohérent
#        avec le libellé » (champ nomfic, ancre namedest).
#   v1.4 02/12/2026 : à défaut du classeur complet, lecture de l'extrait limité au Sicoval
#        (Tables_corres_OCSGE_sicoval.xlsx) diffusé sur GitHub.
# ------------------------- fin de l'historique ---------------
import os
import sys

import openpyxl
from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsVectorLayer,
                       QgsVectorFileWriter, QgsCoordinateTransformContext, QgsField,
                       QgsFeature, QgsFields, QgsWkbTypes, QgsProcessingFeedback,
                       QgsSpatialIndex, QgsGeometry)
from qgis.PyQt.QtCore import QVariant

RACINE = r"E:\idgeo_cpgeom\hackathon"
DATA = os.path.join(RACINE, r"donnees\DATA")
EXTERNES = os.path.join(RACINE, r"donnees\externes")
SORTIE = os.path.join(RACINE, r"resultats\carbone_sicoval.gpkg")
EXCEL = os.path.join(DATA, "Tables_corres_OCSGE.xlsx")
if not os.path.exists(EXCEL):   # dépôt GitHub : extrait limité au Sicoval, mêmes valeurs
    EXCEL = os.path.join(DATA, "Tables_corres_OCSGE_sicoval.xlsx")
SIREN_SICOVAL = 243100633
CRS = QgsCoordinateReferenceSystem("EPSG:2154")
GROUPES_PRAIRIES = {"17": "estives_landes", "18": "prairie_permanente",
                    "19": "prairie_temporaire"}
# Statut des zones AUc d'après leur libellé long (lecture des règlements, 02/12/2026)
SEUIL_ARTEFACT_M2 = 1.0   # en deçà : micro-géométrie (résidu de digitalisation), contrôle qualité
MOTS_FERMEE = ("fermée temporairement", "subordonnée à une modification",
               "protéger de toute urbanisation", "réserve foncière")

QgsApplication.setPrefixPath(r"C:\Program Files\QGIS 3.44.13\apps\qgis-ltr", True)
APP = QgsApplication([], False)
APP.initQgis()
sys.path.append(r"C:\Program Files\QGIS 3.44.13\apps\qgis-ltr\python\plugins")
import processing  # noqa: E402
from processing.core.Processing import Processing  # noqa: E402
Processing.initialize()
FEEDBACK = QgsProcessingFeedback()


def charger(chemin, nom, couche=None):
    """Charge une couche vecteur, impose l'EPSG:2154 et vérifie sa validité."""
    source = f"{chemin}|layername={couche}" if couche else chemin
    lyr = QgsVectorLayer(source, nom, "ogr")
    if not lyr.isValid():
        raise RuntimeError(f"Couche invalide : {source}")
    if lyr.crs().authid() != "EPSG:2154":
        print(f"  {nom} : SCR lu « {lyr.crs().description()} » -> EPSG:2154 imposé")
        lyr.setCrs(CRS)
    return lyr


def run(alg, params):
    """Lance un algorithme Processing et renvoie la couche de sortie."""
    params.setdefault("OUTPUT", "TEMPORARY_OUTPUT")
    return processing.run(alg, params, feedback=FEEDBACK)["OUTPUT"]


def ecrire(lyr, nom):
    """Écrit une couche dans le GeoPackage de sortie (remplace la couche existante)."""
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName = "GPKG"
    opts.layerName = nom
    opts.fileEncoding = "UTF-8"
    opts.actionOnExistingFile = (QgsVectorFileWriter.CreateOrOverwriteLayer
                                 if os.path.exists(SORTIE)
                                 else QgsVectorFileWriter.CreateOrOverwriteFile)
    err = QgsVectorFileWriter.writeAsVectorFormatV3(lyr, SORTIE,
                                                    QgsCoordinateTransformContext(), opts)
    if err[0] != QgsVectorFileWriter.NoError:
        raise RuntimeError(f"Écriture de {nom} : {err}")
    print(f"  -> {nom} : {lyr.featureCount()} entités")


def ecrire_table(nom, champs, lignes):
    """Écrit une table attributaire (sans géométrie) dans le GeoPackage."""
    fields = QgsFields()
    for n, t in champs:
        fields.append(QgsField(n, t))
    mem = QgsVectorLayer("None", nom, "memory")
    mem.dataProvider().addAttributes(fields.toList())
    mem.updateFields()
    feats = []
    for ligne in lignes:
        f = QgsFeature(mem.fields())
        f.setAttributes(list(ligne))
        feats.append(f)
    mem.dataProvider().addFeatures(feats)
    ecrire(mem, nom)


def preparer_reference():
    """Communes et contour du Sicoval."""
    print("Communes et contour")
    com = charger(os.path.join(DATA, "communes_bdtopo_ca_du_sicoval.shp"), "communes")
    com = run("native:fixgeometries", {"INPUT": com})
    com = run("native:retainfields", {"INPUT": com, "FIELDS": ["insee", "lib_com"]})
    ecrire(com, "communes")
    con = charger(os.path.join(DATA, "contour_bdtopo_ca_du_sicoval.shp"), "contour")
    ecrire(run("native:fixgeometries", {"INPUT": con}), "contour")
    return com


def preparer_ocsge(com):
    """OCS GE 2019 et 2022 : correction, découpage communal, surface en ha."""
    for an in (2019, 2022):
        print(f"OCS GE {an}")
        ocs = charger(os.path.join(DATA, f"OCSGENG_{an}_Sicoval.shp"), f"ocsge_{an}")
        ocs = run("native:fixgeometries", {"INPUT": ocs})
        ocs = run("native:retainfields", {"INPUT": ocs,
                                          "FIELDS": ["ID", "CODE_CS", "CODE_US", "MILLESIME"]})
        ocs = run("native:intersection", {"INPUT": ocs, "OVERLAY": com,
                                          "OVERLAY_FIELDS": ["insee"]})
        ocs = run("native:multiparttosingleparts", {"INPUT": ocs})
        ocs = run("native:fieldcalculator", {"INPUT": ocs, "FIELD_NAME": "surf_ha",
                                             "FIELD_TYPE": 0, "FIELD_LENGTH": 12,
                                             "FIELD_PRECISION": 4,
                                             "FORMULA": "$area / 10000"})
        ecrire(ocs, f"ocsge_{an}")


def preparer_rpg():
    """Prairies du RPG 2019 et 2022 (groupes 17, 18, 19), géométries corrigées."""
    src = os.path.join(EXTERNES, "rpg_2019_2022_sicoval.gpkg")
    for an in (2019, 2022):
        print(f"RPG {an}")
        rpg = charger(src, f"rpg_{an}", f"rpg_{an}")
        rpg = run("native:extractbyexpression", {
            "INPUT": rpg, "EXPRESSION": "\"code_group\" IN ('17', '18', '19')"})
        rpg = run("native:fixgeometries", {"INPUT": rpg})
        rpg = run("native:fieldcalculator", {
            "INPUT": rpg, "FIELD_NAME": "type_prairie", "FIELD_TYPE": 2,
            "FIELD_LENGTH": 30,
            "FORMULA": "CASE WHEN \"code_group\" = '17' THEN 'estives_landes' "
                       "WHEN \"code_group\" = '18' THEN 'prairie_permanente' "
                       "ELSE 'prairie_temporaire' END"})
        ecrire(rpg, f"rpg_prairies_{an}")


def preparer_complements():
    """Zones humides (inventaire CD31) et peupleraies de la BD Forêt v2."""
    print("Zones humides et peupleraies")
    zh = charger(os.path.join(DATA, "r_zhumides_Sicoval.shp"), "zones_humides")
    ecrire(run("native:fixgeometries", {"INPUT": zh}), "zones_humides")
    bdf = charger(os.path.join(DATA, "BD_FORET_2019.gpkg"), "bdforet", "formation_vegetale")
    bdf = run("native:extractbyexpression", {"INPUT": bdf,
                                             "EXPRESSION": "\"TFV\" = 'Peupleraie'"})
    ecrire(run("native:fixgeometries", {"INPUT": bdf}), "peupleraies_bdforet")


def statut_zone(libelle, libelong):
    """Statut d'ouverture d'une zone AUc d'après son libellé long (contrôle qualité)."""
    txt = (libelong or "").lower()
    lib = (libelle or "").upper()
    if any(m.lower() in txt for m in MOTS_FERMEE):
        return "fermee_selon_reglement"
    if "centre ancien" in txt or lib.startswith("AU0"):
        return "a_verifier"            # libellé long incohérent / AU0 souvent fermée
    if lib.startswith(("AU", "1AU")) or "urbanis" in txt:
        return "ouverte"
    return "a_verifier"                # libellé « U » sur une zone typée AUc


def controle_qualite_plu(brut, com):
    """Contrôle qualité de tout le zonage PLU fourni (609 zones) ; une ligne par anomalie.

    Contrôles : géométrie invalide dans la source, micro-géométrie (< SEUIL_ARTEFACT_M2),
    chevauchement entre zones (> 1 m²), identifiant de document (idurba) absent, typezone
    incohérent avec le libellé, zone AUc fermée ou ambiguë d'après son règlement."""
    print("PLU : contrôle qualité du zonage")
    # Code commune de chaque zone (plus grande superposition), pour lisibilité du rapport
    jointe = run("native:joinattributesbylocation", {
        "INPUT": run("native:fixgeometries", {"INPUT": brut}), "JOIN": com, "PREDICATE": [0],
        "JOIN_FIELDS": ["insee"], "METHOD": 2, "PREFIX": "com_"})
    insee_de = {f["gid"]: f["com_insee"] for f in jointe.getFeatures()}
    lignes = []

    def anomalie(f, controle, detail, action, geom=None, zone_au=None):
        """Ajoute une anomalie ; geom : géométrie à localiser (la zone par défaut)."""
        g = geom if geom is not None else f.geometry()
        if zone_au is None:
            zone_au = f["typezone"] == "AUc" or (f["libelle"] or "").upper().startswith("AU")
        lignes.append(([f["gid"], f["typezone"], f["libelle"], f["idurba"] or "",
                        insee_de.get(f["gid"]) or "", controle, detail, action,
                        round(g.area(), 3), "oui" if zone_au else "non"], g))

    feats = list(brut.getFeatures())
    index = QgsSpatialIndex()
    for f in feats:
        index.addFeature(f)
    par_id = {f.id(): f for f in feats}
    vus = set()
    for f in feats:
        g = f.geometry()
        lib = (f["libelle"] or "").upper()
        if not g.isGeosValid():
            anomalie(f, "geometrie_invalide", "Géométrie invalide dans la source",
                     "corrigée (native:fixgeometries)")
        if g.area() < SEUIL_ARTEFACT_M2:
            anomalie(f, "micro_geometrie",
                     f"Surface < {SEUIL_ARTEFACT_M2:g} m² : résidu de digitalisation probable",
                     "statut artefact_geometrie, exclue des scénarios" if f["typezone"] == "AUc"
                     else "signalée (zone U, sans effet sur les scénarios)")
        if not f["idurba"]:
            anomalie(f, "idurba_absent", "Identifiant du document d'urbanisme absent",
                     "code commune par jointure spatiale")
        if f["typezone"] == "AUc" and "AU" not in lib:
            anomalie(f, "libelle_incoherent", f"Zone typée AUc libellée « {f['libelle']} »",
                     "conservée (typezone fait foi), statut a_verifier ou ouverte")
        # Lien vers le règlement : présent, et section citée cohérente avec le libellé
        # (un sous-secteur « UAb2 » relève normalement du chapitre « UA »)
        nomfic = f["nomfic"] or ""
        if not nomfic:
            anomalie(f, "reglement_absent", "Aucun fichier de règlement référencé (nomfic vide)",
                     "signalée")
        elif "namedest=" in nomfic:
            section = nomfic.split("namedest=", 1)[1].strip()
            if section and not lib.startswith(section.upper()):
                anomalie(f, "libelle_reglement_incoherent",
                         f"Zone « {f['libelle']} » renvoyant au chapitre « {section} » du règlement",
                         "signalée (vérifier la règle applicable)")
        if f["typezone"] == "U" and lib.startswith("AU"):
            anomalie(f, "libelle_incoherent", f"Zone typée U libellée « {f['libelle']} »",
                     "conservée en variante (servitude de projet)")
        if f["typezone"] == "AUc" and g.area() >= SEUIL_ARTEFACT_M2:
            st = statut_zone(f["libelle"], f["libelong"])
            if st != "ouverte":
                anomalie(f, f"statut_{st}", (f["libelong"] or "")[:150],
                         "variante prudente : exclue" if st == "fermee_selon_reglement"
                         else "signalée à l'AUAT")
        for autre_id in index.intersects(g.boundingBox()):
            if autre_id == f.id() or (autre_id, f.id()) in vus:
                continue
            vus.add((f.id(), autre_id))
            inter = g.intersection(par_id[autre_id].geometry())
            if inter and not inter.isEmpty() and inter.area() > 1:
                autre = par_id[autre_id]
                au = any(z["typezone"] == "AUc" or (z["libelle"] or "").upper().startswith("AU")
                         for z in (f, autre))
                anomalie(f, "chevauchement",
                         f"Chevauche la zone gid {autre['gid']} ({autre['typezone']} "
                         f"{autre['libelle']}) sur {inter.area():.1f} m²",
                         "signalé (surface comptée une fois par zone AU)" if au else "signalé",
                         geom=inter, zone_au=au)
    # Couche localisée des anomalies (géométrie de la zone, ou du recouvrement)
    cq = QgsVectorLayer("MultiPolygon?crs=EPSG:2154", "controle_qualite_plu", "memory")
    cq.dataProvider().addAttributes([QgsField(n, t) for n, t in (
        ("gid", QVariant.LongLong), ("typezone", QVariant.String), ("libelle", QVariant.String),
        ("idurba", QVariant.String), ("insee", QVariant.String), ("controle", QVariant.String),
        ("detail", QVariant.String), ("action", QVariant.String), ("surf_m2", QVariant.Double),
        ("zone_au", QVariant.String))])
    cq.updateFields()
    nouv = []
    for attrs, g in lignes:
        g = QgsGeometry(g)
        if g.type() != QgsWkbTypes.PolygonGeometry or g.wkbType() == QgsWkbTypes.GeometryCollection:
            g = g.convertToType(QgsWkbTypes.PolygonGeometry, True)   # garde les polygones
        else:
            g.convertToMultiType()
        nf = QgsFeature(cq.fields())
        nf.setAttributes(attrs)
        nf.setGeometry(g)
        nouv.append(nf)
    ok, _ = cq.dataProvider().addFeatures(nouv)
    if not ok or cq.featureCount() != len(lignes):
        raise RuntimeError(f"Contrôle qualité : {cq.featureCount()} entités écrites "
                           f"sur {len(lignes)}")
    ecrire(cq, "controle_qualite_plu")
    lignes = [a for a, _ in lignes]
    bilan = {}
    for l in lignes:
        bilan[l[5]] = bilan.get(l[5], 0) + 1
    for k, n in sorted(bilan.items()):
        print(f"     {k:34s} {n:3d}")


def preparer_plu(com):
    """Zones AUc (support des scénarios) + zone U « AU » signalée en variante."""
    print("PLU : zones à urbaniser")
    plu = charger(os.path.join(DATA, "zone_U_AU_Sicoval_Octobre_2026.gpkg"), "plu",
                  "zone_u_au_sicoval_octobre_2026")
    controle_qualite_plu(plu, com)
    plu = run("native:fixgeometries", {"INPUT": plu})
    plu = run("native:extractbyexpression", {
        "INPUT": plu, "EXPRESSION": "\"typezone\" = 'AUc' OR "
                                    "(\"typezone\" = 'U' AND upper(\"libelle\") LIKE 'AU%')"})
    plu = run("native:joinattributesbylocation", {
        "INPUT": plu, "JOIN": com, "PREDICATE": [0], "JOIN_FIELDS": ["insee"],
        "METHOD": 2, "PREFIX": "com_"})            # METHOD 2 = plus grande intersection
    plu = run("native:retainfields", {"INPUT": plu, "FIELDS": [
        "gid", "idurba", "typezone", "libelle", "libelong", "datappro", "destdomi",
        "com_insee"]})
    # Champs calculés en Python : statut, identifiant lisible, surface
    mem = plu
    mem.startEditing()
    for nom, typ in (("statut", QVariant.String), ("id_zone", QVariant.String),
                     ("surf_ha", QVariant.Double)):
        mem.addAttribute(QgsField(nom, typ))
    mem.updateFields()
    for f in mem.getFeatures():
        if f.geometry().area() < SEUIL_ARTEFACT_M2:
            st = "artefact_geometrie"          # contrôle qualité : résidu de digitalisation
        elif f["typezone"] == "U":
            st = "variante_U_servitude_projet"
        else:
            st = statut_zone(f["libelle"], f["libelong"])
        f["statut"] = st
        f["id_zone"] = f"{f['com_insee']}_{f['libelle']}_{f['gid']}"
        f["surf_ha"] = f.geometry().area() / 10000
        mem.updateFeature(f)
    mem.commitChanges()
    ecrire(mem, "zones_au")
    stats = {}
    for f in mem.getFeatures():
        n, s = stats.get(f["statut"], (0, 0))
        stats[f["statut"]] = (n + 1, s + f["surf_ha"])
    for k, (n, s) in sorted(stats.items()):
        print(f"     {k:30s} {n:3d} zones {s:7.1f} ha")


def preparer_tables_excel():
    """Tables ALDO/MUSE du classeur : correspondance CS x US et stocks par commune."""
    print("Classeur ALDO / MUSE (lecture longue : ~1 min)")
    wb = openpyxl.load_workbook(EXCEL, read_only=True, data_only=True)
    # 1. Grille CS x US -> poste ALDO, mise en longueur
    ws = wb["tab_corres_aldo_ocsge"]
    rows = list(ws.iter_rows(values_only=True))
    entete = rows[0]
    corres = []
    for r in rows[1:]:
        if not r[0]:
            continue
        for us, val in zip(entete[1:], r[1:]):
            if us and val:
                poste = str(val).split("_sol_stock")[0].replace(".", " ")
                corres.append((r[0], us, poste))
    ecrire_table("corres_ocsge_aldo_muse", [("code_cs", QVariant.String),
                                            ("code_us", QVariant.String),
                                            ("poste_aldo", QVariant.String)], corres)
    # 2. Stocks de référence et stocks ALDO des communes du Sicoval, en longueur
    ws = wb["stocks_communes_2023"]
    it = ws.iter_rows(values_only=True)
    h = next(it)
    refs, aldo = [], []
    for r in it:
        if r[2] != SIREN_SICOVAL:
            continue
        insee, nom, zpc = str(r[0]), r[1], r[5]
        for col, val in zip(h, r):
            col = str(col)
            if col.endswith("_stock_de_reference_tC_ha-1"):
                # « forêt feuillu_biomasse_vivante » -> poste « forêt feuillu »,
                # réservoir « biomasse_vivante » (les postes n'ont pas de « _ »)
                poste, reservoir = col.replace("_stock_de_reference_tC_ha-1", "").split("_", 1)
                refs.append((insee, nom, zpc, poste, reservoir, float(val)))
            elif col.endswith("_surface_ha") or col.endswith("_stock_total_tC") or col == "stock_tC":
                aldo.append((insee, nom, col, float(val or 0)))
    ecrire_table("ref_stocks_aldo_communes", [
        ("insee", QVariant.String), ("nom", QVariant.String), ("zpc", QVariant.String),
        ("poste_aldo", QVariant.String), ("reservoir", QVariant.String),
        ("stock_ref_tc_ha", QVariant.Double)], refs)
    ecrire_table("aldo_communes_2023", [
        ("insee", QVariant.String), ("nom", QVariant.String),
        ("variable", QVariant.String), ("valeur", QVariant.Double)], aldo)


def main():
    """Enchaîne les préparations ; chaque couche du GeoPackage est remplacée (le fichier
    n'est pas supprimé : il peut être ouvert dans QGIS et contient les couches du script 03)."""
    com = preparer_reference()
    preparer_ocsge(com)
    preparer_rpg()
    preparer_complements()
    preparer_plu(com)
    preparer_tables_excel()
    print(f"Terminé : {SORTIE}")


if __name__ == "__main__":
    try:
        main()
    finally:
        APP.exitQgis()
