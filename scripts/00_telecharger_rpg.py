# -*- coding: utf-8 -*-
# ============================================================
# HACKATHON GEODATALAB 2026 - Défi AUAT « stocks de carbone des sols du Sicoval »
# 00 - Téléchargement des RPG 2019 et 2022 (parcelles graphiques, IGN / ASP)
#
# Source : WFS de la Géoplateforme IGN (https://data.geopf.fr/wfs/ows),
#          couches RPG.2019:parcelles_graphiques et RPG.2022:parcelles_graphiques.
# Principe : requêtes GetFeature paginées (GeoJSON, EPSG:2154) sur l'emprise du
#            Sicoval, puis conservation des parcelles qui intersectent le contour.
# Sortie : donnees/externes/rpg_2019_2022_sicoval.gpkg (couches rpg_2019, rpg_2022).
# Pourquoi : aligner le millésime du RPG sur celui de l'OCS GE (le RPG fourni dans
#            donnees/DATA est un produit 2024/2025 sans millésime renseigné).
# Exécution (PowerShell) :
#   & "C:\Program Files\QGIS 3.44.13\bin\python-qgis-ltr.bat" scripts\00_telecharger_rpg.py
# ============================================================
# ------------------------------------------------------------
# HISTORIQUE DES VERSIONS (anciennes versions : old/)
#   v1 02/12/2026 : création (pilote WFS de GDAL : 0 entité, filtre d'emprise mal transmis).
#   v2 02/12/2026 : requêtes GetFeature paginées directes en GeoJSON.
# ------------------------- fin de l'historique ---------------
import json
import os
import urllib.parse
import urllib.request

from osgeo import gdal, ogr, osr

RACINE = r"E:\idgeo_cpgeom\hackathon"
CONTOUR = os.path.join(RACINE, r"donnees\DATA\contour_bdtopo_ca_du_sicoval.shp")
SORTIE = os.path.join(RACINE, r"donnees\externes\rpg_2019_2022_sicoval.gpkg")
URL_WFS = "https://data.geopf.fr/wfs/ows"
COUCHES = {"rpg_2019": "RPG.2019:parcelles_graphiques",
           "rpg_2022": "RPG.2022:parcelles_graphiques"}
CHAMPS = ["id_parcel", "surf_parc", "code_cultu", "code_group", "culture_d1", "culture_d2"]
TAILLE_PAGE = 5000

gdal.UseExceptions()


def contour_sicoval(chemin):
    """Renvoie la géométrie OGR du contour du Sicoval (union des entités)."""
    ds = ogr.Open(chemin)
    geom = None
    for f in ds.GetLayer(0):
        g = f.GetGeometryRef().Clone()
        geom = g if geom is None else geom.Union(g)
    return geom


def pages_wfs(couche, bbox):
    """Itère sur les entités GeoJSON du WFS, page par page (EPSG:2154)."""
    debut = 0
    while True:
        params = {"SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature",
                  "TYPENAMES": couche, "SRSNAME": "EPSG:2154",
                  "BBOX": "{},{},{},{},urn:ogc:def:crs:EPSG::2154".format(*bbox),
                  "COUNT": TAILLE_PAGE, "STARTINDEX": debut, "SORTBY": "id_parcel",
                  "OUTPUTFORMAT": "application/json"}
        url = URL_WFS + "?" + urllib.parse.urlencode(params)
        with urllib.request.urlopen(url, timeout=300) as rep:
            data = json.load(rep)
        entites = data.get("features", [])
        yield from entites
        if len(entites) < TAILLE_PAGE:
            break
        debut += TAILLE_PAGE


def main():
    """Télécharge chaque millésime et l'écrit dans le GeoPackage de sortie."""
    if os.path.exists(SORTIE):
        os.remove(SORTIE)
    contour = contour_sicoval(CONTOUR)
    xmin, xmax, ymin, ymax = contour.GetEnvelope()
    bbox = (xmin - 100, ymin - 100, xmax + 100, ymax + 100)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(2154)
    dst = ogr.GetDriverByName("GPKG").CreateDataSource(SORTIE)
    for nom, couche in COUCHES.items():
        lyr = dst.CreateLayer(nom, srs, ogr.wkbMultiPolygon, ["GEOMETRY_NAME=geom"])
        for champ in CHAMPS:
            typ = ogr.OFTReal if champ == "surf_parc" else ogr.OFTString
            lyr.CreateField(ogr.FieldDefn(champ, typ))
        lyr.CreateField(ogr.FieldDefn("millesime", ogr.OFTInteger))
        lu = garde = 0
        dst.StartTransaction()
        for ent in pages_wfs(couche, bbox):
            lu += 1
            geom = ogr.CreateGeometryFromJson(json.dumps(ent["geometry"]))
            if geom is None or not geom.Intersects(contour):
                continue
            f = ogr.Feature(lyr.GetLayerDefn())
            for champ in CHAMPS:
                val = ent["properties"].get(champ)
                if val is not None:
                    f.SetField(champ, val)
            f.SetField("millesime", int(nom[-4:]))
            f.SetGeometry(ogr.ForceToMultiPolygon(geom))
            lyr.CreateFeature(f)
            garde += 1
        dst.CommitTransaction()
        print(f"{nom} : {garde} parcelles dans le Sicoval ({lu} lues dans l'emprise)")
    dst = None


if __name__ == "__main__":
    main()
