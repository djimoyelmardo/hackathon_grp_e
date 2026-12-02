# -*- coding: utf-8 -*-
# ============================================================
# HACKATHON GEODATALAB 2026 - Défi AUAT « stocks de carbone des sols du Sicoval »
# 02 - Figures des phases 1 et 2 (préparation des données, correspondance ALDO)
#
# Entrée : resultats/carbone_sicoval.gpkg (script 01).
# Sorties (cartes/) : fig01_territoire_zones_au.png, fig02_dialogue_intersection.png,
#   fig03_dialogue_jointure_au.png, fig04_surfaces_postes_aldo.png,
#   fig05_prairies_rpg.png
# Exécution (PowerShell) :
#   & "C:\Program Files\QGIS 3.44.13\bin\python-qgis-ltr.bat" scripts\02_figures_phases_1_2.py
# ============================================================
# ------------------------------------------------------------
# HISTORIQUE DES VERSIONS (anciennes versions : old/)
#   v1 02/12/2026 : création.
#   v1.1 02/12/2026 : sous-titre de la figure 1 mis à jour (60 AUc réelles, 1 résidu écarté).
# ------------------------- fin de l'historique ---------------
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import outils_carto as oc  # noqa: E402

APP = oc.demarrer_qgis()
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from qgis.core import (QgsVectorLayer, QgsProject, QgsPalLayerSettings,  # noqa: E402
                       QgsVectorLayerSimpleLabeling, QgsTextFormat, QgsTextBufferSettings)
from qgis.PyQt.QtGui import QColor, QFont  # noqa: E402

DATA = os.path.join(oc.RACINE, r"donnees\DATA")
FIG = oc.DOSSIER_FIG
STATUTS = [("ouverte", "#E69F00", "AUc ouverte"),
           ("fermee_selon_reglement", "#0072B2", "AUc fermée d'après le règlement"),
           ("a_verifier", "#CC79A7", "AUc à vérifier (libellés incohérents)"),
           ("variante_U_servitude_projet", "#7F7F7F", "Zone U « AU » (servitude de projet)")]


def etiquettes_communes(lyr):
    """Étiquette les communes par leur nom (gris, halo blanc)."""
    pal = QgsPalLayerSettings()
    pal.fieldName = "lib_com"
    fmt = QgsTextFormat()
    fmt.setFont(QFont("Calibri"))
    fmt.setSize(7)
    fmt.setColor(QColor("#404040"))
    buf = QgsTextBufferSettings()
    buf.setEnabled(True)
    buf.setSize(0.8)
    buf.setColor(QColor("white"))
    fmt.setBuffer(buf)
    pal.setFormat(fmt)
    lyr.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    lyr.setLabelsEnabled(True)


def figure_territoire():
    """Carte 1 : le Sicoval, ses communes et les zones AU selon leur statut."""
    com = oc.couche("communes", "Communes (BD TOPO)")
    oc.style_contour(com, "#8C8C8C", 0.25, "245,245,240,255")
    etiquettes_communes(com)
    con = oc.couche("contour", "Limite du Sicoval")
    oc.style_contour(con, "#1F3864", 0.8)
    au = oc.couche("zones_au", "Zones à urbaniser des PLU")
    oc.style_categories(au, "statut", STATUTS, contour="#404040", largeur=0.15)
    oc.exporter_carte(os.path.join(FIG, "fig01_territoire_zones_au.png"),
                      "Le Sicoval et ses zones à urbaniser",
                      [au, con, com], [au, con, com],
                      sous_titre="61 zones, 315,6 ha (60 AUc et 1 zone U « AU »), "
                                 "statut contrôlé d'après le règlement ; 1 résidu de 0,006 m² écarté",
                      source="Sources : IGN BD TOPO ; Géoportail de l'urbanisme (oct. 2026). "
                             "Traitement : groupe E, hackathon Geodatalab 2026. "
                             "SCR : RGF93 / Lambert-93 (EPSG:2154)")


def captures_dialogues():
    """Captures des dialogues Processing avec les paramètres utilisés au script 01."""
    ocs = QgsVectorLayer(os.path.join(DATA, "OCSGENG_2022_Sicoval.shp"),
                         "OCSGENG_2022_Sicoval", "ogr")
    com = QgsVectorLayer(os.path.join(DATA, "communes_bdtopo_ca_du_sicoval.shp"),
                         "communes_bdtopo_ca_du_sicoval", "ogr")
    plu = QgsVectorLayer(os.path.join(DATA, "zone_U_AU_Sicoval_Octobre_2026.gpkg")
                         + "|layername=zone_u_au_sicoval_octobre_2026",
                         "zone_U_AU_Sicoval_Octobre_2026", "ogr")
    for lyr in (ocs, com, plu):
        QgsProject.instance().addMapLayer(lyr)
    oc.capturer_dialogue("native:intersection",
                         {"INPUT": ocs, "OVERLAY": com, "OVERLAY_FIELDS": ["insee"],
                          "OUTPUT": "TEMPORARY_OUTPUT"},
                         os.path.join(FIG, "fig02_dialogue_intersection.png"))
    oc.capturer_dialogue("native:joinattributesbylocation",
                         {"INPUT": plu, "JOIN": com, "PREDICATE": [0],
                          "JOIN_FIELDS": ["insee"], "METHOD": 2, "PREFIX": "com_",
                          "OUTPUT": "TEMPORARY_OUTPUT"},
                         os.path.join(FIG, "fig03_dialogue_jointure_au.png"))


def graphiques():
    """Graphiques : surfaces par poste ALDO (2022) et prairies du RPG 2019 / 2022."""
    cx = sqlite3.connect(oc.GPKG)
    rows = cx.execute("""SELECT COALESCE(c.poste_aldo, 'eau (sans poste ALDO)'), SUM(o.surf_ha)
                         FROM ocsge_2022 o LEFT JOIN corres_ocsge_aldo_muse c
                         ON c.code_cs = o.CODE_CS AND c.code_us = o.CODE_US
                         GROUP BY 1 ORDER BY 2""").fetchall()
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
    ax.barh([r[0] for r in rows], [r[1] for r in rows], color="#2F5496")
    for i, r in enumerate(rows):
        ax.text(r[1] + 150, i, f"{r[1]:,.0f} ha".replace(",", "\u202f"), va="center", fontsize=8)
    ax.set_xlabel("Surface (ha)")
    ax.set_title("OCS GE 2022 traduite en postes ALDO (table MUSE brute)", fontsize=11)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_xlim(0, max(r[1] for r in rows) * 1.18)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "fig04_surfaces_postes_aldo.png"))
    plt.close(fig)
    data = {}
    for an in (2019, 2022):
        sql = f"SELECT type_prairie, SUM(surf_parc) FROM rpg_prairies_{an} GROUP BY 1"
        for typ, ha in cx.execute(sql):   # surf_parc : surface déclarée, en ha
            data.setdefault(typ, {})[an] = ha
    fig, ax = plt.subplots(figsize=(7, 3.2), dpi=150)
    types = ["prairie_permanente", "prairie_temporaire", "estives_landes"]
    libs = ["Prairies permanentes", "Prairies temporaires", "Estives et landes"]
    x = range(len(types))
    for k, (an, col) in enumerate(((2019, "#56B4E9"), (2022, "#0072B2"))):
        vals = [data.get(t, {}).get(an, 0) for t in types]
        ax.bar([i + (k - 0.5) * 0.38 for i in x], vals, 0.38, label=str(an), color=col)
        for i, v in zip(x, vals):
            ax.text(i + (k - 0.5) * 0.38, v + 8, f"{v:.0f}", ha="center", fontsize=8)
    ax.set_xticks(list(x), libs)
    ax.set_ylabel("Surface déclarée (ha)")
    ax.set_title("Prairies déclarées au RPG dans le Sicoval", fontsize=11)
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "fig05_prairies_rpg.png"))
    plt.close(fig)
    print("  graphiques -> fig04, fig05")


if __name__ == "__main__":
    try:
        figure_territoire()
        captures_dialogues()
        graphiques()
    finally:
        APP.exitQgis()
