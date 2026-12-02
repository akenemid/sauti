#!/bin/sh
# ============================================================================
#  Sauti — installation du moteur vocal privé sur un NAS (Synology, QNAP, Linux)
#
#  Ce script installe deux conteneurs Docker :
#    sauti-serveur  le moteur vocal (transcription, reconnaissance de la langue)
#    sauti-tunnel   le tunnel Cloudflare, qui donne au serveur son adresse https
#  Aucun port n'est ouvert sur le NAS.
#
#  À exécuter en administrateur (root) :
#    - par SSH :              sudo sh installer-sauti.sh
#    - ou sans SSH (Synology) : Panneau de configuration > Planificateur de tâches
#      > Créer > Tâche planifiée > Script défini par l'utilisateur, utilisateur « root »
#
#  Remplissez les valeurs ci-dessous, ou donnez-les sur la ligne de commande :
#    sudo TUNNEL_TOKEN="eyJ..." ADRESSE="https://sauti.mon-domaine.com" sh installer-sauti.sh
# ============================================================================

# --- Valeurs à remplir -------------------------------------------------------
# Jeton du tunnel Cloudflare : la longue chaîne qui suit « --token » (obligatoire).
TUNNEL_TOKEN="${TUNNEL_TOKEN:-}"
# Adresse publique choisie dans Cloudflare, par exemple https://sauti.mon-domaine.com (conseillé).
ADRESSE="${ADRESSE:-}"
# Jeton d'accès à saisir dans l'application. Laissé vide : le script en crée un.
SAUTI_TOKEN="${SAUTI_TOKEN:-}"
# Modèle vocal : auto (choix selon la mémoire), 1b (le plus précis) ou 300m (le plus léger).
SAUTI_ASR="${SAUTI_ASR:-auto}"
# Dossier d'installation. Laissé vide : docker/sauti sur le premier volume du NAS.
DOSSIER="${DOSSIER:-}"
# ----------------------------------------------------------------------------

IMAGE="ghcr.io/akenemid/sauti-serveur:1.0.0"
APPLICATION="https://akenemid.github.io"
PATH="/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:/usr/syno/bin:/share/CACHEDEV1_DATA/.qpkg/container-station/bin:$PATH"; export PATH
ERREURS=0; AVIS=0

dire()   { printf '%s\n' "$*"; [ -n "$RAPPORT" ] && printf '%s\n' "$*" >> "$RAPPORT"; }
titre()  { dire ""; dire "== $* =="; }
bien()   { dire "  [ok]      $*"; }
avis()   { dire "  [avis]    $*"; AVIS=$((AVIS + 1)); }
echec()  { dire "  [ERREUR]  $*"; ERREURS=$((ERREURS + 1)); }
arret()  { echec "$*"; dire ""; dire "Installation interrompue. Corrigez le point signalé puis relancez le script."; exit 1; }

RAPPORT=""
[ "$(id -u)" = "0" ] || { echo "Ce script doit être lancé en administrateur : sudo sh installer-sauti.sh"; exit 1; }

# --- Dossier d'installation --------------------------------------------------
if [ -z "$DOSSIER" ]; then
  for v in /volume1 /volume2 /volume3 /volume4 /share/CACHEDEV1_DATA /share/Container; do
    [ -d "$v/docker" ] && { DOSSIER="$v/docker/sauti"; break; }
  done
  [ -z "$DOSSIER" ] && for v in /volume1 /volume2 /share/CACHEDEV1_DATA; do [ -d "$v" ] && { DOSSIER="$v/docker/sauti"; break; }; done
  [ -z "$DOSSIER" ] && DOSSIER="/opt/sauti"
fi
mkdir -p "$DOSSIER" || { echo "Impossible de créer le dossier $DOSSIER"; exit 1; }
cd "$DOSSIER" || exit 1
RAPPORT="$DOSSIER/rapport-installation.txt"
: > "$RAPPORT"; chmod 600 "$RAPPORT"
dire "Sauti — installation du moteur vocal privé"
dire "Date : $(date '+%Y-%m-%d %H:%M')   Dossier : $DOSSIER"

# --- 1. Vérifications --------------------------------------------------------
titre "1. Vérification du NAS"
command -v docker >/dev/null 2>&1 || arret "Docker est introuvable. Sur Synology, installez « Container Manager » depuis le Centre de paquets, puis relancez."
docker info >/dev/null 2>&1 || arret "Docker est installé mais ne répond pas. Ouvrez Container Manager une fois, puis relancez."
if docker compose version >/dev/null 2>&1; then COMPOSE="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then COMPOSE="docker-compose"
else arret "La commande « docker compose » est introuvable. Mettez Container Manager à jour."; fi
bien "Docker $(docker version --format '{{.Server.Version}}' 2>/dev/null) et $COMPOSE"

ARCH="$(uname -m)"
case "$ARCH" in
  x86_64|amd64)
    if grep -qw avx2 /proc/cpuinfo 2>/dev/null; then bien "Processeur Intel/AMD 64 bits avec AVX2"
    elif grep -qw avx /proc/cpuinfo 2>/dev/null; then bien "Processeur Intel/AMD 64 bits avec AVX"
    else avis "Processeur 64 bits sans AVX (Celeron ou Atom) : cas non vérifié en atelier. L'essai final dira s'il convient."; fi ;;
  aarch64|arm64) avis "Processeur ARM 64 bits : image fournie mais non essayée en atelier. L'essai final dira si elle convient." ;;
  *) arret "Processeur $ARCH non pris en charge (il faut un processeur 64 bits Intel, AMD ou ARM)." ;;
esac
CPUS="$(grep -c '^processor' /proc/cpuinfo 2>/dev/null)"; [ -n "$CPUS" ] || CPUS=1
MEM_MO="$(awk '/^MemTotal:/ {printf "%d", $2/1024}' /proc/meminfo 2>/dev/null)"; [ -n "$MEM_MO" ] || MEM_MO=0
LIBRE_MO="$(df -Pm "$DOSSIER" 2>/dev/null | awk 'NR==2 {print $4}')"; [ -n "$LIBRE_MO" ] || LIBRE_MO=0
bien "$CPUS cœur(s), $MEM_MO Mo de mémoire, $LIBRE_MO Mo libres sur le disque"
[ "$MEM_MO" -ge 1800 ] || arret "Mémoire insuffisante : il faut au moins 2 Go (4 Go conseillés)."
[ "$LIBRE_MO" -ge 4000 ] || avis "Moins de 4 Go libres sur le disque : le téléchargement du modèle peut échouer."

if [ "$SAUTI_ASR" = "auto" ]; then
  if [ "$MEM_MO" -ge 3500 ]; then SAUTI_ASR="1b"; else SAUTI_ASR="300m"; fi
  bien "Modèle vocal retenu selon la mémoire : $SAUTI_ASR"
fi
case "$SAUTI_ASR" in 1b|300m) : ;; *) arret "SAUTI_ASR doit valoir auto, 1b ou 300m (valeur reçue : $SAUTI_ASR)." ;; esac

# Demande des valeurs manquantes si le script est lancé à la main dans un terminal.
if [ -z "$TUNNEL_TOKEN" ] && [ -t 0 ]; then printf 'Jeton du tunnel Cloudflare (chaîne après --token) : '; read -r TUNNEL_TOKEN; fi
if [ -z "$ADRESSE" ] && [ -t 0 ]; then printf 'Adresse publique, par exemple https://sauti.mon-domaine.com (Entrée pour passer) : '; read -r ADRESSE; fi
TUNNEL_TOKEN="$(printf '%s' "$TUNNEL_TOKEN" | tr -d ' \r\n\t"')"
ADRESSE="$(printf '%s' "$ADRESSE" | tr -d ' \r\n\t"' | sed 's#/*$##')"
case "$ADRESSE" in ""|https://*) : ;; http://*) arret "L'adresse publique doit commencer par https://" ;; *) ADRESSE="https://$ADRESSE" ;; esac
[ -n "$TUNNEL_TOKEN" ] || arret "Le jeton du tunnel Cloudflare manque (TUNNEL_TOKEN). Créez le tunnel dans Cloudflare : Networking > Tunnels > Create Tunnel, option Docker, puis copiez la chaîne après --token."
[ "${#TUNNEL_TOKEN}" -ge 80 ] || avis "Le jeton du tunnel paraît court (${#TUNNEL_TOKEN} caractères) : vérifiez qu'il est copié en entier."

if [ -z "$SAUTI_TOKEN" ] && [ -f "$DOSSIER/.env" ]; then SAUTI_TOKEN="$(sed -n 's/^SAUTI_TOKEN=//p' "$DOSSIER/.env" | head -n 1)"; fi
if [ -z "$SAUTI_TOKEN" ]; then
  SAUTI_TOKEN="$(head -c 24 /dev/urandom 2>/dev/null | od -An -tx1 2>/dev/null | tr -d ' \n')"
  [ "${#SAUTI_TOKEN}" -ge 32 ] || SAUTI_TOKEN="$(openssl rand -hex 24 2>/dev/null)"
  [ "${#SAUTI_TOKEN}" -ge 32 ] || SAUTI_TOKEN="$(cat /proc/sys/kernel/random/uuid /proc/sys/kernel/random/uuid 2>/dev/null | tr -d '\n-')"
  bien "Jeton d'accès créé (${#SAUTI_TOKEN} caractères aléatoires)"
fi
[ "${#SAUTI_TOKEN}" -ge 16 ] || arret "Le jeton d'accès doit compter au moins 16 caractères."

# --- 2. Fichiers ---------------------------------------------------------------
titre "2. Écriture de la configuration"
umask 077
cat > "$DOSSIER/.env" <<ENV
SAUTI_TOKEN=$SAUTI_TOKEN
TUNNEL_TOKEN=$TUNNEL_TOKEN
SAUTI_ASR=$SAUTI_ASR
ENV
umask 022
cat > "$DOSSIER/docker-compose.yml" <<YAML
# Sauti — moteur vocal privé, publié en https par un tunnel Cloudflare.
# Fichier écrit par installer-sauti.sh. Les secrets sont dans le fichier .env voisin.
services:
  sauti:
    image: $IMAGE
    container_name: sauti-serveur
    restart: unless-stopped
    environment:
      SAUTI_TOKEN: "\${SAUTI_TOKEN}"
      SAUTI_ASR: "\${SAUTI_ASR}"
      SAUTI_MT: "none"
      SAUTI_ORIGINS: "$APPLICATION"
    volumes:
      - sauti-modeles:/models

  tunnel:
    image: cloudflare/cloudflared:latest
    container_name: sauti-tunnel
    restart: unless-stopped
    command: tunnel --no-autoupdate run
    environment:
      TUNNEL_TOKEN: "\${TUNNEL_TOKEN}"
    depends_on:
      - sauti

volumes:
  sauti-modeles:
YAML
bien "docker-compose.yml et .env écrits dans $DOSSIER"
FICHIERS="-f $DOSSIER/docker-compose.yml"; [ -n "$SAUTI_COMPOSE_EXTRA" ] && FICHIERS="$FICHIERS -f $SAUTI_COMPOSE_EXTRA"
C="$COMPOSE -p sauti --project-directory $DOSSIER $FICHIERS"

# --- 3. Images et démarrage ---------------------------------------------------
titre "3. Téléchargement des images et démarrage"
$C pull >> "$RAPPORT.journal" 2>&1 || { tail -n 5 "$RAPPORT.journal"; arret "Téléchargement des images impossible. Vérifiez l'accès du NAS à internet (ghcr.io et Docker Hub)."; }
bien "Images téléchargées"
$C up -d --remove-orphans >> "$RAPPORT.journal" 2>&1 || { tail -n 8 "$RAPPORT.journal"; arret "Démarrage des conteneurs impossible."; }
bien "Conteneurs démarrés : sauti-serveur et sauti-tunnel"

# --- 4. Attente du moteur (premier lancement : téléchargement du modèle) ------
titre "4. Préparation du moteur vocal"
PRET=0; i=0; MAX=${SAUTI_ATTENTE:-240}        # 240 tours de 10 s = 40 minutes au plus
while [ "$i" -lt "$MAX" ]; do
  ETAT="$(docker inspect --format '{{.State.Status}} {{.RestartCount}}' sauti-serveur 2>/dev/null)"
  case "$ETAT" in
    running*) if docker exec sauti-serveur python -c "import urllib.request,sys;sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:7860/healthz',timeout=4).read()==b'ok' else 1)" >/dev/null 2>&1; then PRET=1; break; fi ;;
    restarting*|exited*|dead*) [ "$i" -ge 6 ] && break ;;
  esac
  if [ $((i % 6)) -eq 0 ]; then
    TAILLE="$(docker exec sauti-serveur du -sm /models 2>/dev/null | awk '{print $1}')"
    printf '  ... modèle en cours de téléchargement : %s Mo reçus\n' "${TAILLE:-0}"
  fi
  i=$((i + 1)); sleep 10
done
if [ "$PRET" = "1" ]; then bien "Moteur vocal prêt ($(docker logs sauti-serveur 2>&1 | grep 'moteurs prêts' | tail -n 1 | sed 's/^.*moteurs prêts/moteurs prêts/'))"
else
  echec "Le moteur vocal n'a pas démarré. Dernières lignes de son journal :"
  docker logs --tail 12 sauti-serveur 2>&1 | sed 's/^/      /' | while IFS= read -r l; do dire "$l"; done
  docker logs sauti-serveur 2>&1 | grep -qi "illegal instruction" && dire "      -> Le processeur de ce NAS ne convient pas à ce moteur."
fi

# --- 5. Essai sur une vraie voix ------------------------------------------------
if [ "$PRET" = "1" ]; then
  titre "5. Essai de transcription sur une vraie voix (haoussa, 7 secondes)"
  ESSAI="$(docker exec -i sauti-serveur python - <<'PY' 2>&1
import json, os, urllib.request
try:
    wav = urllib.request.urlopen("https://akenemid.github.io/sauti/samples/ha.wav", timeout=30).read()
except Exception as e:
    print("SANS_EXTRAIT", e); raise SystemExit
req = urllib.request.Request("http://127.0.0.1:7860/v1/transcribe?prefer=fr,ha,mos", data=wav, method="POST",
                             headers={"Authorization": "Bearer " + os.environ["SAUTI_TOKEN"], "Content-Type": "audio/wav"})
d = json.loads(urllib.request.urlopen(req, timeout=300).read())
lang = d["candidates"][0]["code"] if d.get("candidates") else "?"
print("RESULTAT", lang, d["seconds"], d["ms"], d["text"])
PY
)"
  case "$ESSAI" in
    RESULTAT*)
      LANGUE="$(printf '%s' "$ESSAI" | awk '{print $2}')"; SEC="$(printf '%s' "$ESSAI" | awk '{print $3}')"; MS="$(printf '%s' "$ESSAI" | awk '{print $4}')"
      TEXTE="$(printf '%s' "$ESSAI" | cut -d' ' -f5-)"
      RAPIDITE="$(awk -v ms="$MS" -v s="$SEC" 'BEGIN {printf "%.2f", (ms/1000)/s}')"
      dire "      entendu : $TEXTE"
      if [ "$LANGUE" = "ha" ] && printf '%s' "$TEXTE" | grep -q "barnansa"; then bien "Transcription juste, langue reconnue (haoussa)"; else echec "Transcription inattendue (langue annoncée : $LANGUE)"; fi
      dire "      vitesse : $SEC s de parole traitées en $MS ms, soit $RAPIDITE fois la durée du son"
      if awk -v r="$RAPIDITE" 'BEGIN {exit !(r > 0.9)}'; then
        if [ "$SAUTI_ASR" = "1b" ]; then avis "Ce NAS est lent pour le modèle 1b. Relancez avec le modèle léger : SAUTI_ASR=300m sh installer-sauti.sh"
        else avis "Ce NAS est lent : les réponses arriveront avec retard."; fi
      else bien "Vitesse suffisante pour l'écoute en direct"; fi ;;
    SANS_EXTRAIT*) avis "Essai non fait : l'extrait de voix n'a pas pu être téléchargé depuis $APPLICATION." ;;
    *) echec "L'essai de transcription a échoué : $(printf '%s' "$ESSAI" | tail -n 2 | tr '\n' ' ')" ;;
  esac
fi

# --- 6. Tunnel Cloudflare --------------------------------------------------------
titre "6. Tunnel Cloudflare"
RELIE=0; i=0
while [ "$i" -lt 12 ]; do
  docker logs sauti-tunnel 2>&1 | grep -q "Registered tunnel connection" && { RELIE=1; break; }
  i=$((i + 1)); sleep 5
done
if [ "$RELIE" = "1" ]; then bien "Tunnel relié à Cloudflare"
else
  echec "Le tunnel ne s'est pas relié. Le jeton est probablement incomplet ou erroné. Journal :"
  docker logs --tail 6 sauti-tunnel 2>&1 | cut -c1-200 | sed 's/^/      /' | while IFS= read -r l; do dire "$l"; done
fi
if [ -n "$ADRESSE" ] && [ "$RELIE" = "1" ] && [ "$PRET" = "1" ]; then
  REP=""; i=0
  while [ "$i" -lt 6 ]; do REP="$(curl -fsS --max-time 15 "$ADRESSE/healthz" 2>/dev/null)"; [ "$REP" = "ok" ] && break; i=$((i + 1)); sleep 5; done
  if [ "$REP" = "ok" ]; then bien "Adresse publique jointe : $ADRESSE"
  else echec "L'adresse $ADRESSE ne répond pas. Dans Cloudflare, vérifiez la route du tunnel : nom « $(printf '%s' "$ADRESSE" | sed 's#https://##') », Service URL « http://sauti:7860 »."; fi
elif [ -z "$ADRESSE" ]; then avis "Adresse publique non indiquée : le passage par Cloudflare n'a pas été essayé."; fi

# --- 7. Bilan ---------------------------------------------------------------------
titre "Bilan"
if [ "$ERREURS" -eq 0 ]; then dire "Installation réussie ($AVIS avis)."; else dire "Installation incomplète : $ERREURS erreur(s), $AVIS avis. Voir les lignes [ERREUR] ci-dessus."; fi
dire ""
dire "À saisir dans Sauti (https://akenemid.github.io/sauti/), onglet Réglages, rubrique « Serveur Sauti » :"
dire "  Adresse : ${ADRESSE:-https://sauti.votre-domaine (celle choisie dans Cloudflare)}"
dire "  Jeton   : $SAUTI_TOKEN"
dire "puis « Tester »."
dire ""
# Les administrateurs du NAS peuvent relire le bilan depuis File Station.
if chgrp administrators "$RAPPORT" 2>/dev/null; then chmod 640 "$RAPPORT"; fi
dire "Ce bilan est conservé dans $RAPPORT (il contient le jeton : ne le partagez pas)."
[ "$ERREURS" -eq 0 ]
