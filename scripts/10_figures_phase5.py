# -*- coding: utf-8 -*-
# ============================================================
# HACKATHON GEODATALAB 2026 - Défi AUAT « stocks de carbone des sols du Sicoval »
# 10 - Figures de la phase 5 (scénarios 2031) et fiches par zone AU (inspirées d'ICEtool)
#
# Entrée : resultats/carbone_sicoval.gpkg (script 09).
# Sorties (cartes/) :
#   fig20_carte_pertes_zones.png  : bilan simulé par zone AU (70 % imperméabilisé) ;
#   fig21_scenarios_sicoval.png   : perte, gain potentiel et bilan à 50 / 70 / 100 % ;
#   fig22_zones_pertes.png        : les 15 zones où la perte est la plus forte (70 %) ;
#   fiches/fiche_<id_zone>.png et .pdf : fiche d'une zone (vue aérienne, occupation, stock,
#                                   perte simulée, chiffres clés, graphique).
# Exécution (PowerShell) :
#   & "C:\Program Files\QGIS 3.44.13\bin\python-qgis-ltr.bat" scripts\10_figures_phase5.py
#   Arguments : « fiches » = seulement les fiches ; « toutes » = une fiche par zone AU.
# ============================================================
# ------------------------------------------------------------
# HISTORIQUE DES VERSIONS (anciennes versions : old/)
#   v1 02/12/2026 : création.
#   v2 02/12/2026 : fiches aussi en PDF (vectoriel, pour la carte web : ouvrir et télécharger).
#   v3 02/12/2026 : méthode du groupe (sol seul ; taux = part imperméabilisée ; bilan signé,
#        décomposé en perte et gain potentiel ; seuil d'équilibre), 59 zones AUc.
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
from matplotlib.patches import Polygon as Poly, Patch  # noqa: E402
from matplotlib import colors as mcolors  # noqa: E402
from qgis.core import (QgsProject, QgsFeatureRequest, QgsRectangle, QgsMapSettings,  # noqa: E402
                       QgsMapRendererParallelJob, QgsCoordinateReferenceSystem,
                       QgsMarkerSymbol, QgsGraduatedSymbolRenderer, QgsRendererRange,
                       QgsPalLayerSettings, QgsVectorLayerSimpleLabeling, QgsTextFormat,
                       QgsTextBufferSettings, QgsVectorLayer, QgsFeature)
from qgis.PyQt.QtCore import QSize  # noqa: E402
from qgis.PyQt.QtGui import QColor, QFont  # noqa: E402

FIG = oc.DOSSIER_FIG
FICHES = os.path.join(FIG, "fiches")
C_CO2 = 44 / 12
TEXTE = "#262626"
BLEU = "#1F3864"
ZONES_FICHES = ["31446_1AUE_3720040", "31048_AUZ_2728738", "31169_AU1_4074027"]
GROUPES = [("Cultures", "#E69F00"), ("Prairies", "#009E73"), ("Forêts", "#1B5E20"),
           ("Vergers et vignes", "#CC79A7"), ("Zones humides", "#56B4E9"), ("Eau", "#0072B2"),
           ("Artificiel enherbé ou arbustif", "#BDBDBD"), ("Artificiel arboré", "#8C8C5A"),
           ("Artificiel imperméabilisé", "#4D4D4D")]
COUL_G = dict(GROUPES)
PERTE, GAIN = "#B35806", "#2166AC"
STATUTS = {"ouverte": "AUc ouverte", "fermee_selon_reglement": "AUc fermée d'après le règlement",
           "a_verifier": "AUc à vérifier", "variante_U_servitude_projet": "zone U « AU » (variante)"}


def nb(x, dec=0):
    """Nombre au format français."""
    return f"{x:,.{dec}f}".replace(",", "\u202f").replace(".", ",").replace("-", "−")


def sg(x, dec=0):
    """Nombre signé au format français (un zéro reste sans signe)."""
    t = nb(abs(x), dec)
    return t if float(f"{abs(x):.{dec}f}") == 0 else ("+" if x > 0 else "−") + t


def barres_scenarios(ax, lignes, taille=8):
    """Barres perte / gain potentiel et bilan pour (taux, perte, gain, ha imperméabilisés)."""
    haut = max(max(g, 0) for _, _, g, _ in lignes)
    bas = min(min(p, p + g) for _, p, g, _ in lignes)
    ecart = (haut - bas) or 1
    pas = 1.55                                  # place pour l'étiquette du bilan
    for k, (t, p, g, ha) in enumerate(lignes):
        i = k * pas
        ax.bar(i - 0.2, p, width=0.36, color=PERTE)
        ax.bar(i + 0.2, g, width=0.36, color=GAIN, alpha=0.75)
        ax.plot([i - 0.42, i + 0.42], [p + g, p + g], color="#262626", lw=2.4)
        ax.text(i + 0.45, p + g, f"bilan\n{sg(p + g)} tC\n{sg((p + g) * C_CO2)} tCO₂e", fontsize=taille,
                va="center", color=TEXTE, fontweight="bold")
    ax.axhline(0, color="#262626", lw=0.8)
    ax.set_xticks([k * pas for k in range(len(lignes))], [f"{t} % imperméabilisé\n({nb(ha, 1)} ha)" for t, _, _, ha in lignes],
                  fontsize=8.5)
    ax.set_xlim(-0.55, (len(lignes) - 1) * pas + 1.1)
    ax.set_ylim(bas - 0.12 * ecart, haut + 0.12 * ecart)
    ax.set_ylabel("Variation du stock (tC)", fontsize=8.5, color=TEXTE)
    ax.legend(handles=[Patch(color=PERTE, label="Perte sous les surfaces imperméabilisées"),
                       Patch(color=GAIN, alpha=0.75, label="Espaces verts, à l'équilibre (potentiel)"),
                       plt.Line2D([], [], color="#262626", lw=2.4, label="Bilan")],
              frameon=False, fontsize=7.5, loc="lower left")


def axes_sobres(ax):
    """Axes discrets."""
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#8C8C8C")
    ax.tick_params(colors=TEXTE, labelsize=8.5)


# ------------------------------------------------------------------ figures Sicoval
def figure_scenarios(cx):
    """Fig. 21 : perte, gain potentiel et bilan des 59 AUc à 50 / 70 / 100 %."""
    rows = cx.execute("SELECT taux, perte_imp_tc, gain_vert_tc, ha_impermeabilises FROM bilan_scenarios "
                      "WHERE perimetre = 'auc' AND taux IN (50, 70, 100) ORDER BY taux").fetchall()
    seuil = cx.execute("SELECT seuil_imp_pct FROM bilan_scenarios WHERE perimetre = 'auc'").fetchone()[0]
    fig, ax = plt.subplots(figsize=(9, 4.9), dpi=150)
    barres_scenarios(ax, rows)
    fig.suptitle(f"Artificialiser les 59 zones AUc : au-delà de {nb(seuil)} % de sols imperméabilisés, "
                 "les sols perdent du carbone", fontsize=10.5, color=BLEU, x=0.02, ha="left")
    fig.text(0.01, 0.01, "Le reste de la surface devient des espaces verts, moitié arbustifs, moitié arborés. "
             "Leur gain est un potentiel, atteint après des décennies. Sol seul (0-30 cm).",
             fontsize=7, color="#595959")
    axes_sobres(ax)
    fig.tight_layout(rect=(0, 0.04, 1, 0.94))
    fig.savefig(os.path.join(FIG, "fig21_scenarios_sicoval.png"))
    plt.close(fig)
    print("  figure -> fig21")


def figure_zones(cx):
    """Fig. 22 : les 15 zones où la perte est la plus forte (70 % imperméabilisé)."""
    rows = cx.execute("SELECT lib_com, libelle, statut, surf_ha, bilan_70_tc, ha_forets "
                      "FROM zones_au_scenarios ORDER BY bilan_70_tc LIMIT 15").fetchall()[::-1]
    fig, ax = plt.subplots(figsize=(8.5, 5.6), dpi=150)
    for i, (com, lib, st, surf, b, bois) in enumerate(rows):
        col = "#7F7F7F" if st == "variante_U_servitude_projet" else "#1B5E20" if bois > 0.5 else PERTE
        ax.barh(i, -b, height=0.62, color=col)
        ax.text(-b + 3, i, f"{sg(b)} tC", va="center", fontsize=7.5, color=TEXTE)
    ax.set_yticks(range(len(rows)), [f"{x[0]} - {x[1]} ({nb(x[3], 1)} ha)" for x in rows], fontsize=8)
    ax.set_xlim(0, -rows[-1][4] * 1.12)
    ax.set_xlabel("Perte simulée, 70 % de la surface artificialisée imperméabilisée (tC)", color=TEXTE)
    ax.legend(handles=[Patch(color="#1B5E20", label="Zone contenant plus de 0,5 ha de bois"),
                       Patch(color=PERTE, label="Autre zone AUc"),
                       Patch(color="#7F7F7F", label="Zone U « AU » (variante)")],
              frameon=False, fontsize=7.5, loc="lower right")
    fig.suptitle("Les 15 zones où l'artificialisation coûterait le plus de carbone (70 % imperméabilisé)",
                 fontsize=10.5, color=BLEU, x=0.02, ha="left")
    axes_sobres(ax)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(os.path.join(FIG, "fig22_zones_pertes.png"))
    plt.close(fig)
    print("  figure -> fig22")


def carte_zones():
    """Fig. 20 : bilan simulé par zone, 70 % imperméabilisé (cercles gradués)."""
    z = oc.couche("zones_au_scenarios", "Zones AU")
    pts = QgsVectorLayer("Point?crs=EPSG:2154&field=libelle:string&field=lib_com:string"
                         "&field=perte:double&field=etiq:string", "Bilan simulé (70 % imperméabilisé)", "memory")
    feats = []
    for f in z.getFeatures():
        if f["statut"] == "variante_U_servitude_projet":
            continue                      # variante présentée à part, pas une zone AUc
        p = QgsFeature(pts.fields())
        p.setGeometry(f.geometry().pointOnSurface())
        v = f["bilan_70_tc"]
        p.setAttributes([f["libelle"], f["lib_com"], v,
                         f"{f['libelle']} {sg(v)} tC" if v <= -40 else ""])
        feats.append(p)
    pts.dataProvider().addFeatures(feats)
    QgsProject.instance().addMapLayer(pts, False)
    classes = [(-1e6, -100, 6.0, "#5C2A05", "perte de plus de 100 tC"), (-100, -50, 4.4, "#A34A0B", "50 à 100 tC"),
               (-50, -20, 3.3, "#D9731A", "20 à 50 tC"), (-20, -5, 2.4, "#F6B26B", "5 à 20 tC"),
               (-5, 1e6, 1.6, "#E6E3DF", "moins de 5 tC")]
    rngs = []
    for a, b, taille, col, lib in classes:
        sym = QgsMarkerSymbol.createSimple({"name": "circle", "color": col, "outline_color": "#262626",
                                            "outline_width": "0.2", "size": str(taille)})
        rngs.append(QgsRendererRange(a, b, sym, lib))
    pts.setRenderer(QgsGraduatedSymbolRenderer("perte", rngs))
    pal = QgsPalLayerSettings()
    pal.fieldName = "etiq"
    fmt = QgsTextFormat()
    fmt.setFont(QFont("Calibri"))
    fmt.setSize(7)
    buf = QgsTextBufferSettings()
    buf.setEnabled(True)
    buf.setColor(QColor("white"))
    fmt.setBuffer(buf)
    pal.setFormat(fmt)
    pal.dist = 1.5
    pts.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    pts.setLabelsEnabled(True)
    oc.style_contour(z, "#7F7F7F", 0.15, "200,200,200,255")
    com = oc.couche("communes", "Communes")
    oc.style_contour(com, "#A6A6A6", 0.25, "250,250,247,255")
    con = oc.couche("contour", "Limite du Sicoval")
    oc.style_contour(con, BLEU, 0.8)
    oc.exporter_carte(os.path.join(FIG, "fig20_carte_pertes_zones.png"),
                      "Combien de carbone coûterait l'artificialisation de chaque zone AU ?",
                      [pts, z, con, com], [pts],
                      sous_titre="Bilan de carbone des sols (0-30 cm) si toute la zone est artificialisée, "
                                 "dont 70 % de surface imperméabilisée")


# ------------------------------------------------------------------ fiches
def anneaux(geom):
    """Anneaux extérieurs et trous d'une géométrie (multi)polygone."""
    polys = geom.asMultiPolygon() if geom.isMultipart() else [geom.asPolygon()]
    return [[(p.x(), p.y()) for p in ring] for poly in polys for ring in poly[:1]]


def dessiner(ax, geom, **kw):
    """Dessine une géométrie polygonale avec matplotlib."""
    for r in anneaux(geom):
        ax.add_patch(Poly(r, closed=True, **kw))


def rendu_ortho(emprise, fichier, px=900):
    """Rend l'orthophoto IGN sur une emprise (EPSG:2154) dans une image PNG."""
    ortho = oc.fond_ign()
    ms = QgsMapSettings()
    ms.setLayers([ortho])
    ms.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:2154"))
    ms.setExtent(emprise)
    h = int(px * emprise.height() / emprise.width())
    ms.setOutputSize(QSize(px, h))
    job = QgsMapRendererParallelJob(ms)
    job.start()
    job.waitForFinished()
    job.renderedImage().save(fichier)
    return plt.imread(fichier)


def tuile(ax, y, etiquette, valeur, couleur, h_lab=0.07, h_val=0.105):
    """Tuile de chiffre clé (étiquette sombre au-dessus, valeur colorée) façon ICEtool ;
    y = bas de la tuile, en fraction de l'axe."""
    ax.add_patch(plt.Rectangle((0.06, y + h_val), 0.88, h_lab, color="#1C1C1C",
                               transform=ax.transAxes))
    ax.text(0.5, y + h_val + h_lab / 2, etiquette, ha="center", va="center", color="white",
            fontsize=7.5, transform=ax.transAxes)
    ax.add_patch(plt.Rectangle((0.06, y), 0.88, h_val, color=couleur, transform=ax.transAxes))
    ax.text(0.5, y + h_val / 2, valeur, ha="center", va="center", color="white", fontsize=10.5,
            fontweight="bold", transform=ax.transAxes)


def fiche(cx, id_zone, stocks, communes, contour):
    """Fiche d'une zone AU (PNG)."""
    z = cx.execute("SELECT * FROM zones_au_scenarios WHERE id_zone = ?", (id_zone,)).fetchone()
    noms = [d[0] for d in cx.execute("SELECT * FROM zones_au_scenarios LIMIT 0").description]
    z = dict(zip(noms, z))
    zf = next(oc.couche("zones_au_scenarios").getFeatures(
        QgsFeatureRequest().setFilterExpression(f"\"id_zone\" = '{id_zone}'")))
    zg = zf.geometry()
    d_70 = 0.7 * z["v_imp"] + 0.3 * z["v_vert"]        # stock moyen après artificialisation
    morceaux = []
    for f in stocks.getFeatures(QgsFeatureRequest().setFilterRect(zg.boundingBox())):
        g = f.geometry().intersection(zg)
        if g.isEmpty() or g.area() < 1:
            continue
        d = f["stock_tc_ha"] or 0
        groupe = f["groupe"]
        var = None if groupe.startswith("Artificiel") or groupe == "Eau" else d_70 - d
        morceaux.append((g, groupe, d, var))
    e = QgsRectangle(zg.boundingBox())
    m = max(e.width(), e.height()) * 0.12 + 20
    e.grow(m)
    # emprise carrée-ish pour des vignettes homogènes
    cxm, cym = e.center().x(), e.center().y()
    demi = max(e.width(), e.height() / 0.8) / 2
    e = QgsRectangle(cxm - demi, cym - demi * 0.8, cxm + demi, cym + demi * 0.8)
    os.makedirs(FICHES, exist_ok=True)
    img = rendu_ortho(e, os.path.join(FICHES, f"_ortho_{id_zone}.png"))

    fig = plt.figure(figsize=(14, 8.2), dpi=130)
    gs = fig.add_gridspec(2, 4, height_ratios=[1, 1], hspace=0.28, wspace=0.08,
                          left=0.02, right=0.98, top=0.86, bottom=0.105)
    ext = (e.xMinimum(), e.xMaximum(), e.yMinimum(), e.yMaximum())

    def cadre(ax, titre):
        ax.set_xlim(ext[0], ext[1])
        ax.set_ylim(ext[2], ext[3])
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_title(titre, fontsize=10, color=BLEU, fontweight="bold")
        for s in ax.spines.values():
            s.set_color("#BFBFBF")

    # 1. Localisation dans le Sicoval
    ax = fig.add_subplot(gs[0, 0])
    for f in communes.getFeatures():
        dessiner(ax, f.geometry(), facecolor="#F2F2F2", edgecolor="#BFBFBF", lw=0.3)
    for f in contour.getFeatures():
        dessiner(ax, f.geometry(), facecolor="none", edgecolor=BLEU, lw=1)
        bb = f.geometry().boundingBox()
    c = zg.centroid().asPoint()
    ax.plot(c.x(), c.y(), "o", color="#D55E00", markersize=9, markeredgecolor="white")
    ax.set_xlim(bb.xMinimum(), bb.xMaximum())
    ax.set_ylim(bb.yMinimum(), bb.yMaximum())
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title("Localisation dans le Sicoval", fontsize=10, color=BLEU, fontweight="bold")
    # 2. Vue aérienne
    ax = fig.add_subplot(gs[0, 1])
    ax.imshow(img, extent=ext)
    dessiner(ax, zg, facecolor="none", edgecolor="#FFD400", lw=2)
    cadre(ax, "Vue aérienne (orthophoto IGN)")
    # 3. Occupation du sol 2022
    ax = fig.add_subplot(gs[0, 2])
    vus = []
    for g, grp, d, p in morceaux:
        dessiner(ax, g, facecolor=COUL_G.get(grp or "Eau", "#FFFFFF"), edgecolor="white", lw=0.3)
        if grp not in vus:
            vus.append(grp)
    dessiner(ax, zg, facecolor="none", edgecolor="black", lw=1)
    cadre(ax, "Occupation du sol 2022 (OCS GE)")
    ax.legend(handles=[Patch(color=COUL_G.get(g or "Eau"), label=g or "Eau") for g in
                       [x for x, _ in GROUPES if x in vus]], fontsize=6.5, frameon=False,
              loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=2)
    # 4. Stock 2022 (tC/ha)
    norm = mcolors.Normalize(25, 85)
    cmap = plt.get_cmap("YlOrBr")
    ax = fig.add_subplot(gs[0, 3])
    for g, grp, d, p in morceaux:
        dessiner(ax, g, facecolor=cmap(norm(d)) if d else "#9EC9E2", edgecolor="white", lw=0.3)
    dessiner(ax, zg, facecolor="none", edgecolor="black", lw=1)
    cadre(ax, "Stock 2022 (tC/ha, sol seul)")
    cb = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=cmap), ax=ax, fraction=0.05, pad=0.02,
                      orientation="horizontal")
    cb.ax.tick_params(labelsize=7)
    # 5. Tuiles de chiffres clés
    ax = fig.add_subplot(gs[1, 0])
    ax.axis("off")
    pct_art = 100 * z["ha_deja_artif"] / z["surf_ha"] if z["surf_ha"] else 0
    seuil = z["seuil_imp_pct"]
    pct70 = f" ({sg(z['bilan_70_pct'], 1)} %)" if z["bilan_70_pct"] is not None else ""
    tuiles = [("Surface de la zone", f"{nb(z['surf_ha'], 1)} ha ({nb(pct_art)} % déjà artificialisés)", "#2F5496"),
              ("Sols non artificialisés en 2022", f"{nb(z['ha_non_artif'], 1)} ha, {nb(z['stock_non_artif_tc'])} tC", "#8C5A1E"),
              ("Surface imperméabilisée créée (70 %)", f"{nb(z['ha_imp_70'], 1)} ha", "#7F7F7F"),
              ("Bilan de carbone des sols (70 %)", f"{sg(z['bilan_70_tc'])} tC{pct70}",
               PERTE if z["bilan_70_tc"] < 0 else GAIN),
              ("Seuil d'équilibre", "sans objet" if seuil is None else "perte à tous les taux" if seuil <= 0
               else f"{nb(seuil)} % imperméabilisé", "#1C6E8C")]
    for k, (lab, val, col) in enumerate(tuiles):
        tuile(ax, 0.82 - k * 0.2, lab, val, col)
    # 6. Variation simulée par hectare (70 % imperméabilisé)
    ax = fig.add_subplot(gs[1, 1])
    norm_p = mcolors.Normalize(-45, 45)
    cmap_p = plt.get_cmap("PuOr")
    for g, grp, d, var in morceaux:
        dessiner(ax, g, facecolor="#E0E0E0" if var is None else cmap_p(norm_p(var)), edgecolor="white", lw=0.3)
    dessiner(ax, zg, facecolor="none", edgecolor="black", lw=1)
    cadre(ax, "Variation simulée à 70 % (tC/ha)")
    cb = fig.colorbar(plt.cm.ScalarMappable(norm=norm_p, cmap=cmap_p), ax=ax, fraction=0.05,
                      pad=0.02, orientation="horizontal")
    cb.ax.tick_params(labelsize=7)
    ax.text(0.02, 0.02, "gris : déjà artificialisé, inchangé", transform=ax.transAxes, fontsize=7,
            color=TEXTE, bbox={"facecolor": "white", "alpha": 0.8, "edgecolor": "none"})
    # 7. Graphique des scénarios
    ax = fig.add_subplot(gs[1, 2:])
    barres_scenarios(ax, cx.execute("SELECT taux, perte_imp_tc, gain_vert_tc, ha_impermeabilises FROM scenarios_taux "
                                    "WHERE id_zone = ? AND taux IN (50, 70, 100) ORDER BY taux", (id_zone,)).fetchall())
    ax.set_title("Scénarios 2031 selon la part imperméabilisée", fontsize=10, color=BLEU, fontweight="bold")
    axes_sobres(ax)
    # Titre et pied
    fig.text(0.02, 0.955, f"{z['lib_com']} - zone {z['libelle']}", fontsize=17, color=BLEU,
             fontweight="bold")
    fig.text(0.02, 0.915, f"{STATUTS.get(z['statut'], z['statut'])} ; "
             f"{nb(z['ha_non_artif'], 1)} ha non artificialisés en 2022, dont {nb(z['ha_forets'], 1)} ha de bois", fontsize=11, color="#2F5496")
    fig.text(0.02, 0.006, "Sources : IGN OCS GE NG 2022 et orthophoto ; ADEME ALDO 2023 ; Géoportail de l'urbanisme "
             "(oct. 2026). Méthode ALDO / MUSE, sol seul (0-30 cm). © 2026 Groupe E, hackathon Géodatalab.\n"
             "Toute la surface non artificialisée est artificialisée ; la part non imperméabilisée devient des espaces "
             "verts, moitié arbustifs, moitié arborés. Valeurs estimées, pas mesurées.",
             fontsize=7, color="#595959")
    sortie = os.path.join(FICHES, f"fiche_{id_zone}.png")
    fig.savefig(sortie)
    fig.savefig(sortie[:-4] + ".pdf")
    plt.close(fig)
    os.remove(os.path.join(FICHES, f"_ortho_{id_zone}.png"))
    print(f"  fiche -> {sortie}")


def main():
    """Figures et fiches."""
    cx = sqlite3.connect(oc.GPKG)
    if "fiches" not in sys.argv and "toutes" not in sys.argv:
        figure_scenarios(cx)
        figure_zones(cx)
        carte_zones()
    stocks = oc.couche("stocks_2022")
    communes = oc.couche("communes")
    contour = oc.couche("contour")
    ids = ([r[0] for r in cx.execute("SELECT id_zone FROM zones_au_scenarios ORDER BY id_zone")]
           if "toutes" in sys.argv else ZONES_FICHES)
    for i in ids:
        fiche(cx, i, stocks, communes, contour)
    cx.close()


if __name__ == "__main__":
    try:
        main()
    finally:
        APP.exitQgis()
