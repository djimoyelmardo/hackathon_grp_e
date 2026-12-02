# ============================================================
# HACKATHON GEODATALAB 2026 - Défi AUAT « stocks de carbone des sols du Sicoval »
# 13 - Publication de la carte web sur Alwaysdata (site statique)
#
# Principe : copie par SFTP (scp d'OpenSSH, fourni avec Windows) des seuls fichiers utiles
#   de web/ vers le dossier www/ du compte, racine du site par défaut <compte>.alwaysdata.net.
#   Les modèles (modele_*.html) et l'ancienne page ne sont pas envoyés.
# Prérequis (interface d'administration Alwaysdata) : Accès distant > SSH/SFTP,
#   connexion par mot de passe autorisée pour l'utilisateur du compte.
# Exécution (fenêtre PowerShell, le mot de passe est demandé par scp, jamais écrit ici) :
#   powershell -ExecutionPolicy Bypass -File scripts\13_publier_alwaysdata.ps1 -Compte <nom_du_compte>
# ============================================================
# ------------------------------------------------------------
# HISTORIQUE DES VERSIONS (anciennes versions : old/)
#   v1 02/12/2026 : création.
# ------------------------- fin de l'historique ---------------
param([Parameter(Mandatory = $true)][string]$Compte)

$WEB = "E:\idgeo_cpgeom\hackathon\web"
$A_ENVOYER = @("index.html", "donnees_carte.js", "lib", "logos", "fiches")
$HOTE = "ssh-$Compte.alwaysdata.net"
$CIBLE = "www/"

$chemins = $A_ENVOYER | ForEach-Object { Join-Path $WEB $_ }
foreach ($c in $chemins) { if (-not (Test-Path $c)) { throw "Introuvable : $c (relancer scripts\12_export_carte_web.py)" } }
Write-Host "Envoi de $($A_ENVOYER -join ', ') vers $Compte@${HOTE}:$CIBLE"
& scp -r @chemins "$Compte@${HOTE}:$CIBLE"
if ($LASTEXITCODE -eq 0) { Write-Host "Publié : https://$Compte.alwaysdata.net/" } else { Write-Host "Échec de scp (code $LASTEXITCODE)" }
