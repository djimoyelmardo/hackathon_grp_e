# -*- coding: utf-8 -*-
# ============================================================
# HACKATHON GEODATALAB 2026 - Défi AUAT « stocks de carbone des sols du Sicoval »
# 08 - Figures de la phase 4 (évolution 2019 -> 2022)
#
# Entrée : resultats/carbone_sicoval.gpkg (script 07).
# Sorties (cartes/) :
#   fig15_decomposition_variation.png : variation par origine (observée / déclarative) ;
#   fig16_sankey_transitions.png      : transitions d'occupation observées (210 ha) ;
#   fig17_carreaux_variation.png      : variation observée par carreau de 200 m ;
#   fig18_communes_variation.png      : variation par commune et par origine ;
#   fig19_zoom_evolution.png          : zoom sur le secteur le plus artificialisé (ortho IGN).
# Exécution (PowerShell) :
#   & "C:\Program Files\QGIS 3.44.13\bin\python-qgis-ltr.bat" scripts\08_figures_phase4.py
# ============================================================
# ------------------------------------------------------------
# HISTORIQUE DES VERSIONS (anciennes versions : old/)
#   v1 02/12/2026 : création.
# Argument « graphiques » : ne refait que les graphiques (fig15, 16, 18), pas les cartes.
# ------------------------- fin de l'historique ---------------
import os
import sqlite3
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import outils_carto as oc  # noqa: E402

APP = oc.demarrer_qgis()
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.path import Path  # noqa: E402
from matplotlib.patches import PathPatch, Patch  # noqa: E402
from qgis.core import QgsFeatureRequest, QgsRectangle  # noqa: E402

FIG = oc.DOSSIER_FIG
C_CO2 = 44 / 12
TEXTE = "#262626"
PERTE, GAIN, NEUTRE = "#B35806", "#2166AC", "#EDEDED"
EFFETS = [("artificialisation", "Artificialisation", "#D55E00"),
          ("evolution_artificiel", "Évolution au sein de l'artificiel", "#E69F00"),
          ("autre_changement", "Autre changement agricole ou naturel", "#999999"),
          ("renaturation", "Renaturation", "#009E73"),
          ("reclassement_rpg", "Reclassement déclaratif (RPG)", "#56B4E9")]
GROUPES = [("Cultures", "#E69F00"), ("Prairies", "#009E73"), ("Forêts", "#1B5E20"),
           ("Vergers et vignes", "#CC79A7"), ("Zones humides", "#56B4E9"), ("Eau", "#0072B2"),
           ("Artificiel enherbé ou arbustif", "#BDBDBD"), ("Artificiel arboré", "#8C8C5A"),
           ("Artificiel imperméabilisé", "#4D4D4D")]
COUL_G = dict(GROUPES)


def nb(x, dec=0):
    """Nombre au format français (espace fine des milliers, virgule décimale)."""
    s = f"{x:,.{dec}f}".replace(",", "\u202f").replace(".", ",")
    return s.replace("-", "−")


def axes_sobres(ax):
    """Axes discrets : pas de cadre haut et droit, grille légère."""
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#8C8C8C")
    ax.tick_params(colors=TEXTE, labelsize=9)


def figure_decomposition(cx):
    """Fig. 15 : barres horizontales de la variation par origine, avec sous-totaux."""
    bil = {e: d for e, d in cx.execute("SELECT effet, delta_tc FROM bilan_evolution")}
    obs = sum(v for k, v in bil.items() if k != "reclassement_rpg")
    lignes = [(lib, bil[c], "effet") for c, lib, _ in EFFETS[:4]]
    lignes.append(("Sous-total : changements observés", obs, "total"))
    lignes.append((EFFETS[4][1], bil["reclassement_rpg"], "effet"))
    lignes.append(("Variation nette 2019-2022", obs + bil["reclassement_rpg"], "total"))
    fig, ax = plt.subplots(figsize=(9, 4.9), dpi=150)
    y = list(range(len(lignes)))[::-1]
    for yi, (lib, v, typ) in zip(y, lignes):
        col = "#404040" if typ == "total" else (PERTE if v < 0 else GAIN)
        ax.barh(yi, v, height=0.62, color=col, edgecolor="white", linewidth=1)
        txt = f"{nb(v)} tC  ({nb(v * C_CO2)} tCO₂e)"
        ax.text(v + (25 if v >= 0 else -25), yi, txt, va="center",
                ha="left" if v >= 0 else "right", fontsize=8.5, color=TEXTE,
                fontweight="bold" if typ == "total" else "normal")
    ax.set_yticks(y, [l[0] for l in lignes], fontsize=9,)
    for t, l in zip(ax.get_yticklabels(), lignes):
        if l[2] == "total":
            t.set_fontweight("bold")
    ax.axvline(0, color="#8C8C8C", lw=0.8)
    ax.set_xlim(-3400, 2300)
    ax.set_xlabel("Variation du stock sol + litière à l'équilibre (tC)", color=TEXTE)
    fig.suptitle("Variation 2019-2022 : la perte due aux changements d'occupation est\n"
                 "masquée pour plus de moitié par les reclassements déclaratifs (RPG)",
                 fontsize=11, color="#1F3864", x=0.02, ha="left")
    axes_sobres(ax)
    ax.legend(handles=[Patch(color=PERTE, label="Perte"), Patch(color=GAIN, label="Gain"),
                       Patch(color="#404040", label="Sous-total")], frameon=False, fontsize=8,
              loc="lower right")
    fig.tight_layout()
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(os.path.join(FIG, "fig15_decomposition_variation.png"))
    plt.close(fig)
    print("  figure -> fig15")


def ruban(ax, x0, y0a, y0b, x1, y1a, y1b, couleur):
    """Ruban de Sankey entre deux segments verticaux (courbes de Bézier)."""
    xm = (x0 + x1) / 2
    verts = [(x0, y0a), (xm, y0a), (xm, y1a), (x1, y1a), (x1, y1b), (xm, y1b), (xm, y0b),
             (x0, y0b), (x0, y0a)]
    codes = [Path.MOVETO, Path.CURVE4, Path.CURVE4, Path.CURVE4, Path.LINETO, Path.CURVE4,
             Path.CURVE4, Path.CURVE4, Path.CLOSEPOLY]
    ax.add_patch(PathPatch(Path(verts, codes), facecolor=couleur, edgecolor="none", alpha=0.5))


def figure_sankey(cx):
    """Fig. 16 : transitions observées entre groupes d'occupation (changements OCS GE)."""
    flux = [(a, b, s) for a, b, s in cx.execute(
        "SELECT groupe_2019, groupe_2022, SUM(surf_ha) FROM matrice_transitions "
        "GROUP BY 1, 2 HAVING SUM(surf_ha) >= 0.05")]
    ordre = [g for g, _ in GROUPES]
    gap = 4.0
    tot_g = defaultdict(float)
    tot_d = defaultdict(float)
    for a, b, s in flux:
        tot_g[a] += s
        tot_d[b] += s
    pos_g, pos_d, y = {}, {}, 0.0
    for g in ordre:
        if tot_g.get(g):
            pos_g[g] = y
            y += tot_g[g] + gap
    h_g = y - gap
    y = 0.0
    for g in ordre:
        if tot_d.get(g):
            pos_d[g] = y
            y += tot_d[g] + gap
    h_d = y - gap
    dec_d = (h_g - h_d) / 2          # centre verticalement la colonne de droite
    for g in pos_d:
        pos_d[g] += dec_d
    fig, ax = plt.subplots(figsize=(10, 6.2), dpi=150)
    off_g = dict(pos_g)
    off_d = dict(pos_d)
    flux.sort(key=lambda f: (ordre.index(f[0]), ordre.index(f[1])))
    for a, b, s in flux:
        ruban(ax, 1.0, off_g[a], off_g[a] + s, 4.0, off_d[b], off_d[b] + s, COUL_G[a])
        off_g[a] += s
        off_d[b] += s
    for g, y0 in pos_g.items():
        ax.add_patch(plt.Rectangle((0.82, y0), 0.18, tot_g[g], color=COUL_G[g]))
        ax.text(0.76, y0 + tot_g[g] / 2, f"{g}  {nb(tot_g[g], 1)} ha", ha="right", va="center",
                fontsize=8.5, color=TEXTE)
    for g, y0 in pos_d.items():
        ax.add_patch(plt.Rectangle((4.0, y0), 0.18, tot_d[g], color=COUL_G[g]))
        ax.text(4.24, y0 + tot_d[g] / 2, f"{nb(tot_d[g], 1)} ha  {g}", ha="left", va="center",
                fontsize=8.5, color=TEXTE)
    ax.text(0.91, h_g + 6, "2019", ha="center", fontsize=11, fontweight="bold", color="#1F3864")
    ax.text(4.09, h_g + 6, "2022", ha="center", fontsize=11, fontweight="bold", color="#1F3864")
    ax.set_xlim(-1.6, 6.6)
    ax.set_ylim(h_g + 12, -4)
    ax.axis("off")
    ax.set_title(f"Ce que sont devenus les {nb(sum(tot_g.values()), 1)} ha dont l'occupation a "
                 "changé entre 2019 et 2022", fontsize=11, color="#1F3864", loc="left")
    fig.text(0.01, 0.01, "Source : IGN OCS GE NG 2019 et 2022 (changements de code CS ou US), "
             "postes ALDO selon la table MUSE. Traitement : groupe E.", fontsize=7,
             color="#595959")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(os.path.join(FIG, "fig16_sankey_transitions.png"))
    plt.close(fig)
    print("  figure -> fig16")


def figure_communes(cx):
    """Fig. 18 : variation par commune, barres empilées divergentes par origine."""
    champs = ", ".join(f"dtc_{c}" for c, _, _ in EFFETS)
    rows = cx.execute(f"SELECT lib_com, {champs}, dtc_observe, dtc_total FROM communes_evolution "
                      "ORDER BY dtc_observe DESC").fetchall()
    fig, ax = plt.subplots(figsize=(9, 9.5), dpi=150)
    for i, r in enumerate(rows):
        neg, pos = 0.0, 0.0
        for k, (c, lib, col) in enumerate(EFFETS):
            v = r[1 + k] or 0
            if v < 0:
                ax.barh(i, v, left=neg, color=col, edgecolor="white", linewidth=0.6, height=0.72,
                        hatch="////" if c == "reclassement_rpg" else None)
                neg += v
            elif v > 0:
                ax.barh(i, v, left=pos, color=col, edgecolor="white", linewidth=0.6, height=0.72,
                        hatch="////" if c == "reclassement_rpg" else None)
                pos += v
        ax.plot(r[-1], i, marker="D", color="black", markersize=4, zorder=5)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows], fontsize=8)
    ax.axvline(0, color="#8C8C8C", lw=0.8)
    ax.set_xlabel("Variation du stock 2019-2022 (tC)", color=TEXTE)
    ax.set_title("Variation par commune selon son origine (communes triées par variation "
                 "observée)", fontsize=11, color="#1F3864", loc="left")
    hand = [Patch(facecolor=col, label=lib, hatch="////" if c == "reclassement_rpg" else None,
                  edgecolor="white") for c, lib, col in EFFETS]
    hand.append(plt.Line2D([], [], marker="D", color="black", lw=0, markersize=4,
                           label="Variation nette"))
    ax.legend(handles=hand, frameon=False, fontsize=8, loc="upper right")
    axes_sobres(ax)
    ax.grid(axis="x", color="#E5E5E5", lw=0.6)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "fig18_communes_variation.png"))
    plt.close(fig)
    print("  figure -> fig18")


def carte_carreaux():
    """Fig. 17 : variation observée par carreau de 200 m (palette divergente)."""
    car = oc.couche("carreaux_evolution", "Variation observée par carreau (tC)")
    classes = [(-1e6, -20, "#8C3D04", "perte de plus de 20 tC"),
               (-20, -5, "#D9731A", "perte de 5 à 20 tC"),
               (-5, -1, "#F6C38A", "perte de 1 à 5 tC"),
               (-1, 1, NEUTRE, "variation inférieure à 1 tC"),
               (1, 5, "#9CC3E0", "gain de 1 à 5 tC"),
               (5, 1e6, "#2166AC", "gain de plus de 5 tC")]
    oc.style_gradue(car, "dtc_observe", classes, contour=None)
    com = oc.couche("communes", "Communes")
    oc.style_contour(com, "#7F7F7F", 0.25)
    con = oc.couche("contour", "Limite du Sicoval")
    oc.style_contour(con, "#1F3864", 0.8)
    oc.exporter_carte(os.path.join(FIG, "fig17_carreaux_variation.png"),
                      "Où le carbone des sols a-t-il varié entre 2019 et 2022 ?",
                      [con, com, car], [car, com],
                      sous_titre="Variation due aux changements d'occupation observés (OCS GE), "
                                 "hors reclassements déclaratifs du RPG, par carreau de 200 m",
                      largeur_legende=70)


def carte_zoom(cx):
    """Fig. 19 : zoom sur la commune la plus artificialisée, morceaux modifiés sur ortho."""
    insee, nom = cx.execute("SELECT insee, lib_com FROM communes_evolution "
                            "ORDER BY ha_artificialises DESC LIMIT 1").fetchone()
    ev = oc.couche("evolution_2019_2022", "Évolution")
    sel = ev.materialize(QgsFeatureRequest().setFilterExpression(
        f"\"insee\" = '{insee}' AND \"effet\" <> 'reclassement_rpg'"))
    sel.setName("Changements d'occupation 2019-2022")
    from qgis.core import QgsProject
    QgsProject.instance().addMapLayer(sel, False)
    oc.style_categories(sel, "effet", [(c, col, lib) for c, lib, col in EFFETS[:4]],
                        contour="#000000", largeur=0.25)
    sel.setOpacity(0.85)
    com = oc.couche("communes", "Limite communale")
    oc.style_contour(com, "#FFFFFF", 0.6)
    ortho = oc.fond_ign()
    # emprise : morceaux d'artificialisation de la commune, élargie
    e = QgsRectangle()
    for f in sel.getFeatures():
        if f["effet"] in ("artificialisation", "evolution_artificiel") and f["surf_ha"] > 0.3:
            e.combineExtentWith(f.geometry().boundingBox())
    e.grow(150)
    s_art = cx.execute("SELECT ha_artificialises, dtc_observe FROM communes_evolution "
                       "WHERE insee = ?", (insee,)).fetchone()
    oc.exporter_carte(os.path.join(FIG, "fig19_zoom_evolution.png"),
                      f"{nom} : les changements d'occupation 2019-2022",
                      [sel, com, ortho], [sel], emprise=e, echelle_km=0.2,
                      sous_titre=f"{nb(s_art[0], 1)} ha artificialisés ; variation observée de "
                                 f"{nb(s_art[1])} tC dans la commune",
                      largeur_legende=72)
    return insee, nom


if __name__ == "__main__":
    try:
        cx = sqlite3.connect(oc.GPKG)
        figure_decomposition(cx)
        figure_sankey(cx)
        figure_communes(cx)
        if "graphiques" not in sys.argv:
            carte_carreaux()
            print("  zoom :", carte_zoom(cx))
        cx.close()
    finally:
        APP.exitQgis()
