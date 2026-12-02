#!/bin/sh
# Sauti — mise à jour du moteur vocal et du tunnel. À lancer en administrateur : sudo sh mettre-a-jour-sauti.sh
PATH="/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:/usr/syno/bin:$PATH"; export PATH
[ "$(id -u)" = "0" ] || { echo "À lancer en administrateur : sudo sh mettre-a-jour-sauti.sh"; exit 1; }
DOSSIER="${DOSSIER:-}"
if [ -z "$DOSSIER" ]; then for d in /volume1/docker/sauti /volume2/docker/sauti /volume3/docker/sauti /share/CACHEDEV1_DATA/docker/sauti /share/Container/docker/sauti /opt/sauti; do [ -f "$d/docker-compose.yml" ] && { DOSSIER="$d"; break; }; done; fi
[ -f "$DOSSIER/docker-compose.yml" ] || { echo "Installation introuvable. Indiquez le dossier : sudo DOSSIER=/chemin/sauti sh mettre-a-jour-sauti.sh"; exit 1; }
if docker compose version >/dev/null 2>&1; then COMPOSE="docker compose"; else COMPOSE="docker-compose"; fi
FICHIERS="-f $DOSSIER/docker-compose.yml"; [ -n "$SAUTI_COMPOSE_EXTRA" ] && FICHIERS="$FICHIERS -f $SAUTI_COMPOSE_EXTRA"
C="$COMPOSE -p sauti --project-directory $DOSSIER $FICHIERS"
echo "Mise à jour de Sauti dans $DOSSIER"
$C pull && $C up -d --remove-orphans && docker image prune -f >/dev/null 2>&1
echo "Terminé. Les modèles déjà téléchargés sont conservés. Contrôle : sudo sh verifier-sauti.sh"
