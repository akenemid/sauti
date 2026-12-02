#!/bin/sh
# Sauti — retrait du moteur vocal du NAS. À lancer en administrateur : sudo sh desinstaller-sauti.sh
# Pour effacer aussi les modèles téléchargés (1 Go) : sudo EFFACER_MODELES=oui sh desinstaller-sauti.sh
PATH="/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:/usr/syno/bin:$PATH"; export PATH
[ "$(id -u)" = "0" ] || { echo "À lancer en administrateur : sudo sh desinstaller-sauti.sh"; exit 1; }
docker rm -f sauti-serveur sauti-tunnel >/dev/null 2>&1 && echo "Conteneurs sauti-serveur et sauti-tunnel retirés." || echo "Aucun conteneur Sauti à retirer."
docker network rm sauti_default >/dev/null 2>&1
if [ "${EFFACER_MODELES:-non}" = "oui" ]; then docker volume rm sauti_sauti-modeles >/dev/null 2>&1 && echo "Modèles effacés."; else echo "Modèles conservés (volume sauti_sauti-modeles)."; fi
echo "Le dossier d'installation (docker-compose.yml, .env, rapport) n'est pas effacé : supprimez-le à la main si besoin."
echo "Pensez à supprimer le tunnel dans Cloudflare (Networking > Tunnels) s'il ne sert plus."
