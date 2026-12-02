# -*- coding: utf-8 -*-
# ============================================================
# HACKATHON GEODATALAB 2026 - Défi AUAT « stocks de carbone des sols du Sicoval »
# 90 - Conversion Markdown -> HTML -> Word (LibreOffice sans interface)
#
# Entrée : docs/process_hackaton_group_e.md par défaut, ou le .md passé en 1er argument
#          (images en chemins relatifs à la racine du projet).
# Sortie : <nom du .md>.docx à la racine du projet ; l'ancien .docx est
#          d'abord copié dans old/<nom>_avant_regeneration_<date-heure>.docx.
# Charte : Calibri 11 pt, titres #1F3864 / #2F5496, tableaux bordés #8EA9DB avec en-têtes
#          #D9E2F3 (9,5 pt), code Consolas sur fond #F2F2F2, images centrées 15 cm,
#          légendes en italique.
# Markdown reconnu : titres #, paragraphes, listes « - » et « 1. », tableaux « | »,
#   images ![légende](chemin), blocs ``` , **gras**, *italique*, `code`, liens [t](url).
# Exécution (PowerShell) :
#   & "C:\Program Files\QGIS 3.44.13\bin\python-qgis-ltr.bat" scripts\90_md_vers_docx.py
#   ... scripts\90_md_vers_docx.py docs\note_methodologique_carbone_sicoval.md
# ============================================================
# ------------------------------------------------------------
# HISTORIQUE DES VERSIONS (anciennes versions : old/)
#   v1 02/12/2026 : création.
#   v2 02/12/2026 : source .md en argument (note méthodologique), Word nommé d'après elle.
# ------------------------- fin de l'historique ---------------
import base64
import datetime
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile

RACINE = r"E:\idgeo_cpgeom\hackathon"
SOURCE = os.path.join(RACINE, r"docs\process_hackaton_group_e.md")
SORTIE = os.path.join(RACINE, "process_hackaton_group_e.docx")
SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"
LARGEUR_IMG_PX = 567          # 15 cm à 96 ppp

CSS = """
body { font-family: Calibri; font-size: 11pt; line-height: 130%; }
h1 { font-family: Calibri; color: #1F3864; font-size: 18pt; }
h2 { font-family: Calibri; color: #2F5496; font-size: 14pt; }
h3 { font-family: Calibri; color: #2F5496; font-size: 12pt; }
h4 { font-family: Calibri; color: #2F5496; font-size: 11pt; }
table { border-collapse: collapse; }
td, th { font-family: Calibri; font-size: 9.5pt; border: 1px solid #8EA9DB; padding: 3px; }
th { background: #D9E2F3; }
pre { font-family: Consolas; font-size: 9pt; background: #F2F2F2; }
p.legende { font-style: italic; text-align: center; font-size: 9.5pt; }
"""


def en_ligne(txt):
    """Mise en forme dans la ligne : échappement HTML, gras, italique, code, liens."""
    txt = html.escape(txt, quote=False)
    txt = re.sub(r"`([^`]+)`", r'<font face="Consolas">\1</font>', txt)
    txt = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", txt)
    txt = re.sub(r"(?<![*\w])\*([^*]+)\*(?![*\w])", r"<i>\1</i>", txt)
    txt = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<a href="\2">\1</a>', txt)
    return txt


def image(chemin, legende):
    """Image embarquée (base64) centrée, suivie de sa légende en italique."""
    abs_ = chemin if os.path.isabs(chemin) else os.path.join(RACINE, chemin)
    if not os.path.exists(abs_):
        raise FileNotFoundError(abs_)
    with open(abs_, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    return (f'<p align="center"><img src="data:image/png;base64,{b64}" '
            f'width="{LARGEUR_IMG_PX}"></p>\n<p class="legende" align="center"><i>'
            f'{en_ligne(legende)}</i></p>')


def tableau(lignes):
    """Tableau Markdown -> HTML (la 2e ligne « |---| » est ignorée)."""
    cellules = [[c.strip() for c in l.strip().strip("|").split("|")] for l in lignes]
    out = ['<table border="1" cellspacing="0" cellpadding="3" width="100%">']
    for i, row in enumerate(cellules):
        if i == 1 and all(set(c) <= set("-: ") for c in row):
            continue
        tag = "th" if i == 0 else "td"
        bg = ' bgcolor="#D9E2F3"' if i == 0 else ""
        out.append("<tr>" + "".join(f"<{tag}{bg}>{en_ligne(c)}</{tag}>" for c in row) + "</tr>")
    out.append("</table><p></p>")
    return "\n".join(out)


def md_vers_html(md):
    """Convertit le Markdown simplifié du projet en HTML."""
    lignes = md.splitlines()
    out, i = [], 0
    while i < len(lignes):
        l = lignes[i]
        if l.startswith("```"):
            j = i + 1
            while j < len(lignes) and not lignes[j].startswith("```"):
                j += 1
            out.append("<pre>" + html.escape("\n".join(lignes[i + 1:j])) + "</pre>")
            i = j + 1
            continue
        m = re.match(r"^(#{1,4}) (.*)", l)
        if m:
            n = len(m.group(1))
            out.append(f"<h{n}>{en_ligne(m.group(2))}</h{n}>")
        elif re.match(r"^!\[.*\]\(.*\)\s*$", l):
            leg, chemin = re.match(r"^!\[(.*)\]\((.*)\)", l).groups()
            out.append(image(chemin, leg))
        elif l.startswith("|"):
            j = i
            while j < len(lignes) and lignes[j].startswith("|"):
                j += 1
            out.append(tableau(lignes[i:j]))
            i = j
            continue
        elif re.match(r"^\s*(- |\d+\. )", l):
            ordonnee = bool(re.match(r"^\s*\d+\. ", l))
            tag = "ol" if ordonnee else "ul"
            items = []
            while i < len(lignes) and re.match(r"^\s*(- |\d+\. )", lignes[i]):
                items.append(re.sub(r"^\s*(- |\d+\. )", "", lignes[i]))
                i += 1
            out.append(f"<{tag}>" + "".join(f"<li>{en_ligne(t)}</li>" for t in items) + f"</{tag}>")
            continue
        elif l.strip() == "---":
            out.append('<p style="page-break-before: always"></p>')
        elif l.strip():
            par = [l]
            while i + 1 < len(lignes) and lignes[i + 1].strip() and not re.match(
                    r"^(#|!\[|\||```|\s*- |\s*\d+\. |---)", lignes[i + 1]):
                i += 1
                par.append(lignes[i])
            out.append(f"<p>{en_ligne(' '.join(par))}</p>")
        i += 1
    return ("<!DOCTYPE html><html><head><meta charset=\"utf-8\"><style>" + CSS +
            "</style></head><body>" + "\n".join(out) + "</body></html>")


def main():
    """Produit le .docx ; sauvegarde l'ancien dans old/ avant de le remplacer."""
    source = os.path.join(RACINE, sys.argv[1]) if len(sys.argv) > 1 else SOURCE
    sortie = os.path.join(RACINE, os.path.splitext(os.path.basename(source))[0] + ".docx")
    with open(source, encoding="utf-8") as f:
        contenu = md_vers_html(f.read())
    tmp = tempfile.mkdtemp()
    nom = os.path.splitext(os.path.basename(sortie))[0]
    fic_html = os.path.join(tmp, nom + ".html")
    with open(fic_html, "w", encoding="utf-8") as f:
        f.write(contenu)
    subprocess.run([SOFFICE, "--headless", "--infilter=HTML (StarWriter)",
                    "--convert-to", "docx:MS Word 2007 XML", "--outdir", tmp, fic_html],
                   check=True, capture_output=True)
    produit = os.path.join(tmp, nom + ".docx")
    if os.path.exists(sortie):
        horo = datetime.datetime.now().strftime("%Y%m%d_%H%M")
        shutil.copy2(sortie, os.path.join(RACINE, "old", f"{nom}_avant_regeneration_{horo}.docx"))
    shutil.move(produit, sortie)
    print(f"Word produit : {sortie} ({os.path.getsize(sortie) // 1024} Ko)")


if __name__ == "__main__":
    main()
