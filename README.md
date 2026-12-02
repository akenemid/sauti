# Sauti Écoute

Écoute en direct et traduction des langues d’Afrique de l’Ouest et d’Europe. Application web installable sur téléphone, sans App Store ni Google Play.

**Ouvrir l’application : <https://akenemid.github.io/sauti/>**

Version 1.1.0 — 2 décembre 2026.

- L’application ne contient aucune clé. Chaque utilisateur relie ses propres moteurs dans Réglages : clé Gemini, clé Claude ou serveur Sauti privé.
- Mode d’emploi et fiabilité mesurée : onglet Guide de l’application.
- Ce dépôt contient l’application prête à servir (racine) et le moteur vocal privé (`serveur/`), dont l’image est publiée sous `ghcr.io/akenemid/sauti-serveur`. Les sources de l’application et les mesures sont dans le paquet de livraison `sauti-ecoute-1.0.0.zip`.
- Installer le serveur sur un NAS avec un tunnel Cloudflare : scripts et mode d’emploi dans [`serveur/nas/`](serveur/nas/LISEZ-MOI.md).
- Composants tiers et licences : [`LICENCES-TIERS.txt`](LICENCES-TIERS.txt).

## Version 1.1.0 — quotas de Gemini

Une clé Gemini gratuite est limitée par Google, modèle par modèle, en demandes par minute et par jour ; chaque passage écouté compte pour une demande. La version 1.0.0 choisissait d’office le modèle « Flash » le plus récent, dont le quota gratuit est très réduit. Depuis la version 1.1.0 :

- le modèle au quota gratuit le plus large (Flash-Lite) écoute d’abord ; quand un modèle atteint sa limite du jour, le suivant prend le relais sans perdre le passage ;
- quand Google impose une pause (limite par minute), le passage attend son tour, décompte à l’écran ;
- Réglages affiche les demandes du jour, les limites annoncées par Google et l’heure de remise à zéro (minuit en Californie) ;
- si un serveur Sauti est relié, il prend le relais dès que le quota Gemini du jour est épuisé ;
- les passages sont regroupés quand Gemini écoute (option dans Réglages), ce qui réduit le nombre de demandes.

Pour écouter sans limite journalière : activer la facturation du projet de la clé dans Google AI Studio, ou relier un serveur Sauti (`serveur/`), qui n’a pas de quota.
