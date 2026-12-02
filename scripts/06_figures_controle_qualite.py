# -*- coding: utf-8 -*-
# ============================================================
# HACKATHON GEODATALAB 2026 - Défi AUAT « stocks de carbone des sols du Sicoval »
# 06 - Figures du contrôle qualité
#
# Entrées : donnees/DATA/zone_U_AU_Sicoval_Octobre_2026.gpkg (zonage source),
#           resultats/carbone_sicoval.gpkg (registre_controles, script 05).
# Sorties (cartes/) :
#   fig13_artefact_aureville.png : la micro-géométrie AUc d'Aureville (gid 4044784),
#     vue du quartier puis zoom au mètre ;
#   fig14_registre_controles.png : bilan des 30 contrôles par famille ISO 19157.
# Exécution (PowerShell) :
#   & "C:\Program Files\QGIS 3.44.13\bin\python-qgis-ltr.bat" scripts\06_figures_controle_qualite.py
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
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon as Poly, Circle  # noqa: E402
from qgis.core import QgsVectorLayer, QgsRectangle  # noqa: E402

PLU = os.path.join(oc.RACINE, r"donnees\DATA\zone_U_AU_Sicoval_Octobre_2026.gpkg")
GID_ARTEFACT = 4044784
GID_VRAIE_AU = 4044785
FIG = oc.DOSSIER_FIG
COULEURS = {"AUc": "#E69F00", "U": "#D9D9D9"}


def anneaux(geom):
    """Anneaux extérieurs d'une géométrie (multi)polygone, en listes de (x, y)."""
    polys = geom.asMultiPolygon() if geom.isMultipart() else [geom.asPolygon()]
    return [[(p.x(), p.y()) for p in poly[0]] for poly in polys if poly]


def dessiner(ax, feats, emprise, artefact):
    """Dessine les zones dans l'emprise (rectangle QGIS) ; l'artefact en magenta."""
    for f in feats:
        if not f.geometry().boundingBox().intersects(emprise):
            continue
        art = f["gid"] == GID_ARTEFACT
        for ring in anneaux(f.geometry()):
            ax.add_patch(Poly(ring, closed=True,
                              facecolor="#CC79A7" if art else COULEURS.get(f["typezone"], "#EEEEEE"),
                              edgecolor="#7A1F5C" if art else "#404040",
                              linewidth=1.6 if art else 0.6, alpha=1 if art else 0.85, zorder=3 if art else 2))
    ax.set_xlim(emprise.xMinimum(), emprise.xMaximum())
    ax.set_ylim(emprise.yMinimum(), emprise.yMaximum())
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])


def figure_artefact():
    """Figure 13 : la zone AU d'Aureville et le résidu de 0,006 m² accolé."""
    lyr = QgsVectorLayer(f"{PLU}|layername=zone_u_au_sicoval_octobre_2026", "plu", "ogr")
    feats = list(lyr.getFeatures())
    art = next(f for f in feats if f["gid"] == GID_ARTEFACT)
    vraie = next(f for f in feats if f["gid"] == GID_VRAIE_AU)
    c = art.geometry().centroid().asPoint()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 5.2), dpi=150)
    # Vue du quartier : la vraie zone AU et ses voisines
    e1 = QgsRectangle(vraie.geometry().boundingBox())
    e1.grow(90)
    dessiner(ax1, feats, e1, art)
    ax1.add_patch(Circle((c.x(), c.y()), 9, fill=False, edgecolor="#7A1F5C", linewidth=1.8, zorder=4))
    v = vraie.geometry().centroid().asPoint()
    ax1.text(v.x(), v.y() + 20,
             f"AUc « AU »\n{vraie.geometry().area() / 10000:.2f} ha".replace(".", ","),
             ha="center", fontsize=9, fontweight="bold")
    ax1.annotate("Résidu (agrandi à droite)", (c.x() + 9, c.y() - 4), (c.x() + 45, c.y() - 55),
                 fontsize=8, color="#7A1F5C", arrowprops={"arrowstyle": "->", "color": "#7A1F5C"})
    ax1.plot([e1.xMinimum() + 10, e1.xMinimum() + 60], [e1.yMinimum() + 10] * 2, color="black", lw=2)
    ax1.text(e1.xMinimum() + 35, e1.yMinimum() + 14, "50 m", ha="center", fontsize=8)
    ax1.set_title("Aureville : la zone à urbaniser (1/3 000 environ)", fontsize=10)
    # Zoom au mètre
    e2 = QgsRectangle(c.x() - 0.9, c.y() - 0.7, c.x() + 0.9, c.y() + 0.7)
    dessiner(ax2, feats, e2, art)
    ax2.plot([e2.xMinimum() + 0.1, e2.xMinimum() + 0.6], [e2.yMinimum() + 0.1] * 2, color="black", lw=2)
    ax2.text(e2.xMinimum() + 0.35, e2.yMinimum() + 0.15, "50 cm", ha="center", fontsize=8)
    ax2.text(c.x(), c.y() + 0.35,
             f"AUc « AU », gid {GID_ARTEFACT}\n3 sommets, "
             f"{art.geometry().area():.3f} m²".replace(".", ","),
             ha="center", fontsize=9, color="#7A1F5C", fontweight="bold")
    ax2.set_title("Zoom sur le résidu (environ 1/10)", fontsize=10)
    fig.suptitle("Une « zone à urbaniser » de 0,006 m² : résidu de digitalisation détecté par le "
                 "contrôle qualité", fontsize=11, color="#1F3864", fontweight="bold")
    fig.text(0.01, 0.01, "Source : Géoportail de l'urbanisme, extraction oct. 2026 (PLU d'Aureville "
             "31025_PLU_20260310). Gris : zones U ; orange : zone AUc ; magenta : résidu. "
             "RGF93 / Lambert-93.", fontsize=7, color="#595959")
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    fig.savefig(os.path.join(FIG, "fig13_artefact_aureville.png"))
    plt.close(fig)
    print("  figure -> fig13_artefact_aureville.png")


def figure_registre():
    """Figure 14 : nombre de contrôles OK / Info / Alerte par famille ISO 19157."""
    cx = sqlite3.connect(oc.GPKG)
    n = defaultdict(lambda: defaultdict(int))
    for fam, st in cx.execute("SELECT famille_iso19157, statut FROM registre_controles"):
        n[fam][st] += 1
    cx.close()
    familles = ["Complétude", "Cohérence logique", "Exactitude thématique", "Qualité temporelle"]
    statuts = [("OK", "#0072B2"), ("Info", "#BFBFBF"), ("Alerte", "#E69F00")]
    fig, ax = plt.subplots(figsize=(8, 3.2), dpi=150)
    gauche = [0] * len(familles)
    for st, col in statuts:
        vals = [n[f][st] for f in familles]
        ax.barh(familles, vals, left=gauche, color=col, label=st, edgecolor="white")
        for i, (g, v) in enumerate(zip(gauche, vals)):
            if v:
                ax.text(g + v / 2, i, str(v), ha="center", va="center", fontsize=9,
                        color="white" if st != "Info" else "black")
        gauche = [g + v for g, v in zip(gauche, vals)]
    ax.invert_yaxis()
    ax.set_xlabel("Nombre de contrôles")
    ax.set_title("Registre de contrôle qualité : 30 contrôles par famille (ISO 19157)", fontsize=11)
    ax.legend(frameon=False, ncol=3, loc="lower right")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "fig14_registre_controles.png"))
    plt.close(fig)
    print("  figure -> fig14_registre_controles.png")


if __name__ == "__main__":
    try:
        figure_artefact()
        figure_registre()
    finally:
        APP.exitQgis()
