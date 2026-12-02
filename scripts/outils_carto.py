# -*- coding: utf-8 -*-
# ============================================================
# HACKATHON GEODATALAB 2026 - Défi AUAT « stocks de carbone des sols du Sicoval »
# outils_carto - Fonctions communes : démarrage de QGIS autonome, styles, mise en page
#                cartographique (titre, légende, échelle, nord, source, SCR), captures
#                des dialogues Processing montrant les paramètres.
# Module importé par les scripts de figures (02_, 04_ …), pas exécuté seul.
# ============================================================
# ------------------------------------------------------------
# HISTORIQUE DES VERSIONS (anciennes versions : old/)
#   v1 02/12/2026 : création.
#   v1.1 02/12/2026 : flèche du nord remontée (chevauchait la barre d'échelle).
#   v1.2 02/12/2026 : RPG retiré des sources (méthode du groupe).
# ------------------------- fin de l'historique ---------------
import os
import sys

QGIS_BIN = r"C:\Program Files\QGIS 3.44.13"
RACINE = r"E:\idgeo_cpgeom\hackathon"
GPKG = os.path.join(RACINE, r"resultats\carbone_sicoval.gpkg")
DOSSIER_FIG = os.path.join(RACINE, "cartes")
SOURCE_DEFAUT = ("Sources : IGN OCS GE NG 2019-2022, BD TOPO ; ADEME ALDO 2023 ; "
                 "GPU oct. 2026. Traitement : groupe E, hackathon Geodatalab 2026. "
                 "SCR : RGF93 / Lambert-93 (EPSG:2154)")

from qgis.core import (QgsApplication, QgsProject, QgsVectorLayer, QgsRasterLayer,  # noqa: E402
                       QgsPrintLayout, QgsLayoutItemMap, QgsLayoutItemLabel,
                       QgsLayoutItemLegend, QgsLayoutItemScaleBar, QgsLayoutItemPicture,
                       QgsLayoutPoint, QgsLayoutSize, QgsLayoutExporter, QgsUnitTypes,
                       QgsLayerTree, QgsTextFormat, QgsFillSymbol, QgsSymbol,
                       QgsSingleSymbolRenderer, QgsCategorizedSymbolRenderer,
                       QgsRendererCategory, QgsGraduatedSymbolRenderer, QgsRendererRange,
                       QgsCoordinateReferenceSystem, QgsRectangle, QgsLegendStyle)
from qgis.PyQt.QtCore import QRectF, QTranslator, QLocale  # noqa: E402
from qgis.PyQt.QtGui import QColor, QFont  # noqa: E402

APP = None


def demarrer_qgis(gui=True):
    """Démarre QGIS sans interface principale (GUI activée pour les mises en page et les
    dialogues), charge la traduction française et initialise Processing."""
    global APP
    QgsApplication.setPrefixPath(os.path.join(QGIS_BIN, r"apps\qgis-ltr"), True)
    APP = QgsApplication([], gui)
    APP.initQgis()
    trad = QTranslator(APP)
    if trad.load("qgis_fr", os.path.join(QGIS_BIN, r"apps\qgis-ltr\i18n")):
        APP.installTranslator(trad)
        APP._trad = trad
    sys.path.append(os.path.join(QGIS_BIN, r"apps\qgis-ltr\python\plugins"))
    from processing.core.Processing import Processing
    Processing.initialize()
    return APP


def couche(nom, titre=None, source=GPKG):
    """Charge une couche du GeoPackage de résultats et l'ajoute au projet."""
    lyr = QgsVectorLayer(f"{source}|layername={nom}", titre or nom, "ogr")
    if not lyr.isValid():
        raise RuntimeError(f"Couche invalide : {nom}")
    QgsProject.instance().addMapLayer(lyr, False)
    return lyr


def fond_ign(nom_couche="ORTHOIMAGERY.ORTHOPHOTOS", fmt="image/jpeg", titre="Ortho IGN"):
    """Fond WMTS de la Géoplateforme IGN (XYZ, PM) : orthophoto ou Plan IGN."""
    url = ("https://data.geopf.fr/wmts?SERVICE%3DWMTS%26REQUEST%3DGetTile%26VERSION%3D1.0.0"
           f"%26LAYER%3D{nom_couche}%26STYLE%3Dnormal%26TILEMATRIXSET%3DPM%26FORMAT%3D{fmt}"
           "%26TILEMATRIX%3D{z}%26TILEROW%3D{y}%26TILECOL%3D{x}")
    lyr = QgsRasterLayer(f"type=xyz&url={url}&zmax=19&zmin=0", titre, "wms")
    if not lyr.isValid():
        raise RuntimeError("Fond IGN indisponible")
    QgsProject.instance().addMapLayer(lyr, False)
    return lyr


def style_contour(lyr, couleur="#404040", largeur=0.3, remplissage="0,0,0,0"):
    """Style simple : contour sans remplissage (ou remplissage donné)."""
    sym = QgsFillSymbol.createSimple({"color": remplissage, "outline_color": couleur,
                                      "outline_width": str(largeur)})
    lyr.setRenderer(QgsSingleSymbolRenderer(sym))


def _symbole(lyr, couleur, contour, largeur):
    sym = QgsSymbol.defaultSymbol(lyr.geometryType())
    sym.setColor(QColor(couleur))
    sl = sym.symbolLayer(0)
    if contour is None:
        sl.setStrokeStyle(0)        # Qt.NoPen
    else:
        sl.setStrokeColor(QColor(contour))
        sl.setStrokeWidth(largeur)
    return sym


def style_categories(lyr, champ, classes, contour=None, largeur=0.1):
    """Style catégorisé : classes = [(valeur, couleur, libellé), …]."""
    cats = [QgsRendererCategory(v, _symbole(lyr, c, contour, largeur), lib)
            for v, c, lib in classes]
    lyr.setRenderer(QgsCategorizedSymbolRenderer(champ, cats))


def style_gradue(lyr, champ, classes, contour=None, largeur=0.05):
    """Style gradué à bornes fixes : classes = [(min, max, couleur, libellé), …]."""
    rngs = [QgsRendererRange(a, b, _symbole(lyr, c, contour, largeur), lib)
            for a, b, c, lib in classes]
    rend = QgsGraduatedSymbolRenderer(champ, rngs)
    lyr.setRenderer(rend)


def _texte(layout, texte, x, y, w, h, taille=10, gras=False, couleur="#1F3864"):
    lab = QgsLayoutItemLabel(layout)
    lab.setText(texte)
    fmt = QgsTextFormat()
    f = QFont("Calibri")
    f.setBold(gras)
    fmt.setFont(f)
    fmt.setSize(taille)
    fmt.setColor(QColor(couleur))
    lab.setTextFormat(fmt)
    layout.addLayoutItem(lab)
    lab.attemptMove(QgsLayoutPoint(x, y, QgsUnitTypes.LayoutMillimeters))
    lab.attemptResize(QgsLayoutSize(w, h, QgsUnitTypes.LayoutMillimeters))
    return lab


def exporter_carte(fichier, titre, couches_carte, couches_legende, emprise=None,
                   sous_titre="", source=SOURCE_DEFAUT, largeur=277, hauteur=190,
                   largeur_legende=62, dpi=150, echelle_km=2):
    """Mise en page complète exportée en PNG : carte, titre, sous-titre, légende,
    barre d'échelle, flèche du nord, source et SCR. couches_carte : du dessus au dessous."""
    projet = QgsProject.instance()
    layout = QgsPrintLayout(projet)
    layout.initializeDefaults()
    layout.pageCollection().page(0).setPageSize(
        QgsLayoutSize(largeur, hauteur, QgsUnitTypes.LayoutMillimeters))
    _texte(layout, titre, 6, 4, largeur - 12, 10, taille=16, gras=True)
    if sous_titre:
        _texte(layout, sous_titre, 6, 13, largeur - 12, 7, taille=10, couleur="#2F5496")
    w_carte = largeur - largeur_legende - 14
    carte = QgsLayoutItemMap(layout)
    carte.attemptSetSceneRect(QRectF(6, 21, w_carte, hauteur - 33))
    carte.setFrameEnabled(True)
    carte.setCrs(QgsCoordinateReferenceSystem("EPSG:2154"))
    carte.setLayers(couches_carte)
    if emprise is None:
        emprise = QgsRectangle(couches_carte[0].extent())
        for c in couches_carte[1:]:
            if isinstance(c, QgsVectorLayer):
                emprise.combineExtentWith(c.extent())
    e = QgsRectangle(emprise)
    e.scale(1.04)
    layout.addLayoutItem(carte)
    carte.zoomToExtent(e)
    # Légende limitée aux couches choisies
    leg = QgsLayoutItemLegend(layout)
    leg.setTitle("Légende")
    leg.setAutoUpdateModel(False)
    racine = QgsLayerTree()
    for c in couches_legende:
        racine.addLayer(c)
    leg.model().setRootGroup(racine)
    leg._racine = racine
    leg.setLinkedMap(carte)
    for style in (QgsLegendStyle.Title, QgsLegendStyle.Group, QgsLegendStyle.Subgroup,
                  QgsLegendStyle.SymbolLabel):
        fmt = leg.style(style).textFormat()
        fmt.setFont(QFont("Calibri"))
        fmt.setSize(11 if style == QgsLegendStyle.Title else 9)
        leg.rstyle(style).setTextFormat(fmt)
    layout.addLayoutItem(leg)
    leg.attemptMove(QgsLayoutPoint(w_carte + 10, 21, QgsUnitTypes.LayoutMillimeters))
    # Échelle et nord
    ech = QgsLayoutItemScaleBar(layout)
    ech.setStyle("Single Box")
    ech.setLinkedMap(carte)
    ech.setUnits(QgsUnitTypes.DistanceKilometers)
    ech.setUnitLabel("km")
    ech.setNumberOfSegments(2)
    ech.setNumberOfSegmentsLeft(0)
    ech.setUnitsPerSegment(echelle_km)
    layout.addLayoutItem(ech)
    ech.attemptMove(QgsLayoutPoint(w_carte + 10, hauteur - 32, QgsUnitTypes.LayoutMillimeters))
    nord = QgsLayoutItemPicture(layout)
    nord.setPicturePath(os.path.join(QGIS_BIN, r"apps\qgis-ltr\svg\arrows\NorthArrow_02.svg"))
    layout.addLayoutItem(nord)
    nord.attemptMove(QgsLayoutPoint(w_carte + 10 + largeur_legende - 14, hauteur - 58,
                                    QgsUnitTypes.LayoutMillimeters))
    nord.attemptResize(QgsLayoutSize(10, 12, QgsUnitTypes.LayoutMillimeters))
    _texte(layout, source, 6, hauteur - 11, largeur - 12, 9, taille=7, couleur="#595959")
    exp = QgsLayoutExporter(layout)
    reg = QgsLayoutExporter.ImageExportSettings()
    reg.dpi = dpi
    os.makedirs(os.path.dirname(fichier), exist_ok=True)
    res = exp.exportToImage(fichier, reg)
    if res != QgsLayoutExporter.Success:
        raise RuntimeError(f"Export de {fichier} : code {res}")
    print(f"  carte -> {fichier}")


def capturer_dialogue(alg_id, parametres, fichier, largeur=900, hauteur=620):
    """Ouvre le dialogue Processing d'un algorithme avec ses paramètres et l'enregistre
    en PNG (capture « paramètres utilisés »). Les couches doivent être dans le projet."""
    from processing.gui.AlgorithmDialog import AlgorithmDialog
    alg = QgsApplication.processingRegistry().createAlgorithmById(alg_id)
    dlg = AlgorithmDialog(alg)
    dlg.setParameters(parametres)
    dlg.resize(largeur, hauteur)
    dlg.show()
    for _ in range(20):
        APP.processEvents()
    dlg.grab().save(fichier)
    dlg.close()
    print(f"  capture -> {fichier}")
