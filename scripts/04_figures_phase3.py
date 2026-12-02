# -*- coding: utf-8 -*-
# ============================================================
# HACKATHON GEODATALAB 2026 - Défi AUAT « stocks de carbone des sols du Sicoval »
# 04 - Figures de la phase 3 (stocks 2019 et 2022)
#
# Entrée : resultats/carbone_sicoval.gpkg (script 03).
# Sorties (cartes/) :
#   fig06_stocks_polygones_2022.png  indice MUSE territorialisé (Jenks) par polygone
#   fig07_carreaux_2022.png          stock moyen (tC/ha) par carreau de 200 m
#   fig08_communes_2022.png          stock moyen par commune
#   fig09_zoom_ramonville.png        zoom sur les zones AU de Ramonville / Auzeville
#   fig10_parts_surface_stock.png    part de surface et part de stock par occupation
#   fig11_comparaison_aldo.png       stock par commune : groupe E contre ALDO 2023
#   fig12_polygones_carreaux.png     même secteur en polygones et en carreaux
# Exécution (PowerShell) :
#   & "C:\Program Files\QGIS 3.44.13\bin\python-qgis-ltr.bat" scripts\04_figures_phase3.py
# ============================================================
# ------------------------------------------------------------
# HISTORIQUE DES VERSIONS (anciennes versions : old/)
#   v1 02/12/2026 : création.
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
from qgis.core import QgsRectangle, QgsFeatureRequest  # noqa: E402

FIG = oc.DOSSIER_FIG
BRUNS = ["#FFF5D6", "#F6D18A", "#D9973F", "#A35B1E", "#5C2E0B"]
EAU = "#9EC9E2"
SRC_STOCKS = ("Sources : IGN OCS GE NG, RPG, BD Forêt ; CD31 zones humides ; ADEME ALDO 2023 "
              "(références sol 0-30 cm + litière) ; méthode MUSE. Traitement : groupe E, "
              "hackathon Geodatalab 2026. SCR : RGF93 / Lambert-93 (EPSG:2154)")


def seuils_jenks():
    """Lit les seuils de Jenks calculés par le script 03."""
    cx = sqlite3.connect(oc.GPKG)
    return [r[0] for r in cx.execute("SELECT borne_sup_tc_ha FROM seuils_indice "
                                     "WHERE methode = 'jenks_2022' ORDER BY classe")]


def classes_indice():
    """Classes catégorisées de l'indice MUSE territorialisé, libellées en tC/ha."""
    b = seuils_jenks()
    libs = [f"1 - très faible (≤ {b[0]:.0f} tC/ha)", f"2 - faible ({b[0]:.0f} à {b[1]:.0f})",
            f"3 - moyen ({b[1]:.0f} à {b[2]:.0f})", f"4 - fort ({b[2]:.0f} à {b[3]:.0f})",
            f"5 - très fort (> {b[3]:.0f} tC/ha)"]
    cl = [(i + 1, BRUNS[i], libs[i]) for i in range(5)]
    cl.append((None, EAU, "Eau (non concernée)"))
    return cl


def fonds():
    """Communes (limites) et contour du Sicoval."""
    com = oc.couche("communes", "Limites communales")
    oc.style_contour(com, "#7F7F7F", 0.2)
    con = oc.couche("contour", "Limite du Sicoval")
    oc.style_contour(con, "#1F3864", 0.7)
    return com, con


def carte_polygones():
    """Carte 6 : indice MUSE (Jenks) par polygone OCS GE en 2022."""
    com, con = fonds()
    st = oc.couche("stocks_2022", "Stock sol + litière 2022 (indice MUSE)")
    oc.style_categories(st, "indice_jenks", classes_indice())
    oc.exporter_carte(os.path.join(FIG, "fig06_stocks_polygones_2022.png"),
                      "Stocks de carbone des sols du Sicoval en 2022",
                      [con, com, st], [st, con],
                      sous_titre="Sol 0-30 cm et litière, par polygone d'occupation du sol ; "
                                 "indice MUSE à seuils naturels (Jenks)",
                      source=SRC_STOCKS)
    return com, con


def carte_carreaux(com, con):
    """Carte 7 : stock moyen par carreau de 200 m (2022)."""
    car = oc.couche("carreaux_200m", "Stock moyen 2022 (tC/ha)")
    oc.style_gradue(car, "tc_ha_2022", [
        (0, 40, BRUNS[0], "moins de 40"), (40, 45, BRUNS[1], "40 à 45"),
        (45, 55, BRUNS[2], "45 à 55"), (55, 70, BRUNS[3], "55 à 70"),
        (70, 200, BRUNS[4], "plus de 70")], contour="#FFFFFF", largeur=0.02)
    oc.exporter_carte(os.path.join(FIG, "fig07_carreaux_2022.png"),
                      "Stock de carbone moyen par carreau de 200 m (2022)",
                      [con, com, car], [car, con],
                      sous_titre="Moyenne pondérée par la surface des polygones de chaque carreau "
                                 "(sol 0-30 cm + litière)", source=SRC_STOCKS)


def carte_communes(con):
    """Carte 8 : stock moyen par commune (tC/ha) et stock total en étiquette."""
    cs = oc.couche("communes_stocks", "Stock moyen par commune (tC/ha)")
    oc.style_gradue(cs, "tc_ha_2022", [
        (0, 47, BRUNS[0], "moins de 47"), (47, 49, BRUNS[1], "47 à 49"),
        (49, 52, BRUNS[2], "49 à 52"), (52, 57, BRUNS[3], "52 à 57"),
        (57, 100, BRUNS[4], "plus de 57")], contour="#7F7F7F", largeur=0.2)
    from qgis.core import QgsPalLayerSettings, QgsVectorLayerSimpleLabeling, QgsTextFormat, \
        QgsTextBufferSettings
    from qgis.PyQt.QtGui import QFont, QColor
    pal = QgsPalLayerSettings()
    pal.isExpression = True
    pal.fieldName = "\"lib_com\" || '\\n' || format_number(\"stock_2022_tc\" / 1000, 1) || ' ktC'"
    fmt = QgsTextFormat()
    fmt.setFont(QFont("Calibri"))
    fmt.setSize(6.5)
    buf = QgsTextBufferSettings()
    buf.setEnabled(True)
    buf.setSize(0.7)
    buf.setColor(QColor("white"))
    fmt.setBuffer(buf)
    pal.setFormat(fmt)
    cs.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    cs.setLabelsEnabled(True)
    oc.exporter_carte(os.path.join(FIG, "fig08_communes_2022.png"),
                      "Stock de carbone des sols par commune (2022)",
                      [con, cs], [cs, con],
                      sous_titre="Couleur : stock moyen (tC/ha) ; étiquette : stock total "
                                 "(milliers de tC)", source=SRC_STOCKS)


def carte_zoom(fichier, titre, insee_list, echelle_km=0.25):
    """Zoom sur les zones AU de communes données : orthophoto IGN, indice MUSE, zones AU."""
    ortho = oc.fond_ign()
    st = oc.couche("stocks_2022", "Indice MUSE 2022")
    oc.style_categories(st, "indice_jenks", classes_indice(), contour="#FFFFFF", largeur=0.05)
    st.setOpacity(0.7)
    src = oc.couche("zones_au_stocks", "zones_au_source")
    liste = ", ".join(f"'{i}'" for i in insee_list)
    au = src.materialize(QgsFeatureRequest().setFilterExpression(
        f"\"com_insee\" IN ({liste}) AND \"typezone\" = 'AUc'"))
    au.setName("Zones à urbaniser")
    from qgis.core import QgsProject
    QgsProject.instance().addMapLayer(au, False)
    oc.style_contour(au, "#000000", 0.7)
    from qgis.core import QgsPalLayerSettings, QgsVectorLayerSimpleLabeling, QgsTextFormat, \
        QgsTextBufferSettings
    from qgis.PyQt.QtGui import QFont, QColor
    pal = QgsPalLayerSettings()
    pal.isExpression = True
    pal.fieldName = ("\"libelle\" || ' : ' || format_number(\"surf_ha\", 1) || ' ha, ' || "
                     "format_number(\"stock_2022_tc\", 0) || ' tC'")
    fmt = QgsTextFormat()
    fmt.setFont(QFont("Calibri"))
    fmt.setSize(8)
    buf = QgsTextBufferSettings()
    buf.setEnabled(True)
    buf.setSize(1)
    buf.setColor(QColor("white"))
    fmt.setBuffer(buf)
    pal.setFormat(fmt)
    au.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    au.setLabelsEnabled(True)
    e = au.extent()
    e.grow(250)
    oc.exporter_carte(fichier, titre, [au, st, ortho], [au, st], emprise=e,
                      sous_titre="Indice MUSE 2022 (sol + litière) sur orthophotographie IGN ; "
                                 "contour noir : zones AUc", echelle_km=echelle_km,
                      source=SRC_STOCKS + " ; ortho IGN")


def graphiques():
    """Graphiques : parts de surface et de stock ; comparaison avec ALDO par commune."""
    cx = sqlite3.connect(oc.GPKG)
    rows = cx.execute("""SELECT groupe, part_surf_pct, part_stock_pct, tc_ha FROM synthese_postes
                         WHERE annee = 2022 AND groupe <> 'TOTAL' ORDER BY part_stock_pct""").fetchall()
    fig, ax = plt.subplots(figsize=(8, 4.4), dpi=150)
    y = range(len(rows))
    ax.barh([i + 0.2 for i in y], [r[1] for r in rows], 0.4, color="#BFBFBF", label="Part de la surface")
    ax.barh([i - 0.2 for i in y], [r[2] for r in rows], 0.4, color="#A35B1E", label="Part du stock")
    for i, r in enumerate(rows):
        ax.text(max(r[1], r[2]) + 0.8, i, f"{r[3]:.0f} tC/ha", va="center", fontsize=7.5,
                color="#404040")
    ax.set_yticks(list(y), [r[0] for r in rows], fontsize=8.5)
    ax.set_xlabel("%")
    ax.set_title("Sicoval 2022 : part de la surface et part du stock de carbone", fontsize=11)
    ax.legend(frameon=False, loc="lower right")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "fig10_parts_surface_stock.png"))
    plt.close(fig)

    rows = cx.execute("""SELECT lib_com, stock_2022_tc / 1000, aldo_ref_tc / 1000
                         FROM communes_stocks ORDER BY stock_2022_tc""").fetchall()
    fig, ax = plt.subplots(figsize=(8, 7.5), dpi=150)
    y = range(len(rows))
    ax.barh([i + 0.2 for i in y], [r[2] for r in rows], 0.4, color="#BFBFBF",
            label="ALDO 2023 (sol + litière, Corine Land Cover)")
    ax.barh([i - 0.2 for i in y], [r[1] for r in rows], 0.4, color="#2F5496",
            label="Groupe E (OCS GE 2022 + RPG + zones humides)")
    ax.set_yticks(list(y), [r[0] for r in rows], fontsize=7.5)
    ax.set_xlabel("Stock de carbone sol + litière (milliers de tC)")
    ax.set_title("Stock par commune : notre estimation et ALDO", fontsize=11)
    ax.legend(frameon=False, loc="lower right", fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "fig11_comparaison_aldo.png"))
    plt.close(fig)
    print("  graphiques -> fig10, fig11")


def comparaison_echelles():
    """Figure 12 : le même secteur (Labège / Escalquens) en polygones et en carreaux."""
    from qgis.core import QgsProject
    QgsProject.instance().removeAllMapLayers()
    e = QgsRectangle(579200, 6268200, 583200, 6271200)
    st = oc.couche("stocks_2022", "Polygones OCS GE (indice MUSE)")
    oc.style_categories(st, "indice_jenks", classes_indice())
    oc.exporter_carte(os.path.join(FIG, "fig12a_polygones.png"), "Polygones OCS GE",
                      [st], [st], emprise=e, largeur=180, hauteur=130, largeur_legende=55,
                      echelle_km=0.5, sous_titre="Indice MUSE 2022", source=SRC_STOCKS)
    car = oc.couche("carreaux_200m", "Carreaux de 200 m (tC/ha)")
    oc.style_gradue(car, "tc_ha_2022", [
        (0, 40, BRUNS[0], "moins de 40"), (40, 45, BRUNS[1], "40 à 45"),
        (45, 55, BRUNS[2], "45 à 55"), (55, 70, BRUNS[3], "55 à 70"),
        (70, 200, BRUNS[4], "plus de 70")], contour="#FFFFFF", largeur=0.05)
    oc.exporter_carte(os.path.join(FIG, "fig12b_carreaux.png"), "Carreaux de 200 m",
                      [car], [car], emprise=e, largeur=180, hauteur=130, largeur_legende=55,
                      echelle_km=0.5, sous_titre="Stock moyen 2022", source=SRC_STOCKS)
    # Assemblage côte à côte
    import matplotlib.image as mpimg
    fig, axs = plt.subplots(1, 2, figsize=(14, 5.2), dpi=150)
    for ax, f in zip(axs, ("fig12a_polygones.png", "fig12b_carreaux.png")):
        ax.imshow(mpimg.imread(os.path.join(FIG, f)))
        ax.axis("off")
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "fig12_polygones_carreaux.png"))
    plt.close(fig)
    print("  comparaison -> fig12")


if __name__ == "__main__":
    try:
        if "zoom" not in sys.argv:          # argument « zoom » : ne refaire que le zoom
            com, con = carte_polygones()
            carte_carreaux(com, con)
            carte_communes(con)
        carte_zoom(os.path.join(FIG, "fig09_zoom_ramonville.png"),
                   "Zoom : zones à urbaniser de Ramonville-Saint-Agne", ["31446"])
        if "zoom" not in sys.argv:
            graphiques()
            comparaison_echelles()
    finally:
        APP.exitQgis()
