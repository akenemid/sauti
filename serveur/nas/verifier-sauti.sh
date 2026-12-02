#!/bin/sh
# Sauti — état du moteur vocal installé sur le NAS. À lancer en administrateur : sudo sh verifier-sauti.sh
PATH="/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:/usr/syno/bin:$PATH"; export PATH
[ "$(id -u)" = "0" ] || { echo "À lancer en administrateur : sudo sh verifier-sauti.sh"; exit 1; }
ADRESSE="${ADRESSE:-}"
echo "Sauti — état du moteur vocal ($(date '+%Y-%m-%d %H:%M'))"
for c in sauti-serveur sauti-tunnel; do
  E="$(docker inspect --format '{{.State.Status}}, redémarrages : {{.RestartCount}}, depuis {{.State.StartedAt}}' "$c" 2>/dev/null)"
  [ -n "$E" ] && echo "  $c : $E" || echo "  $c : ABSENT"
done
if docker exec sauti-serveur python -c "import urllib.request,sys;sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:7860/healthz',timeout=4).read()==b'ok' else 1)" >/dev/null 2>&1; then
  echo "  moteur vocal : prêt — $(docker logs sauti-serveur 2>&1 | grep 'moteurs prêts' | tail -n 1 | sed 's/^.*voix : /voix : /')"
else echo "  moteur vocal : PAS PRÊT"; fi
N="$(docker logs sauti-tunnel 2>&1 | grep -c 'Registered tunnel connection')"
[ "$N" -ge 1 ] && echo "  tunnel Cloudflare : relié ($N connexion(s) enregistrée(s))" || echo "  tunnel Cloudflare : NON RELIÉ"
docker stats --no-stream --format '  mémoire {{.Name}} : {{.MemUsage}}' sauti-serveur sauti-tunnel 2>/dev/null
if [ -n "$ADRESSE" ]; then
  R="$(curl -fsS --max-time 15 "${ADRESSE%/}/healthz" 2>/dev/null)"
  [ "$R" = "ok" ] && echo "  adresse publique : répond ($ADRESSE)" || echo "  adresse publique : NE RÉPOND PAS ($ADRESSE)"
fi
echo ""; echo "Dernières lignes du serveur (durées seulement, jamais de son ni de texte) :"
docker logs --tail 8 sauti-serveur 2>&1 | cut -c1-180 | sed 's/^/  /'
echo ""; echo "Dernières lignes du tunnel :"
docker logs --tail 5 sauti-tunnel 2>&1 | cut -c1-180 | sed 's/^/  /'
