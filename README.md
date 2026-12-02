# Sauti Écoute

Écoute en direct et traduction des langues d’Afrique de l’Ouest et d’Europe. Application web installable sur téléphone, sans App Store ni Google Play.

**Ouvrir l’application : <https://akenemid.github.io/sauti/>**

Version 1.0.0 — 1er décembre 2026.

- L’application ne contient aucune clé. Chaque utilisateur relie ses propres moteurs dans Réglages : clé Gemini, clé Claude ou serveur Sauti privé.
- Mode d’emploi et fiabilité mesurée : onglet Guide de l’application.
- Ce dépôt contient l’application prête à servir (racine) et le moteur vocal privé (`serveur/`), dont l’image est publiée sous `ghcr.io/akenemid/sauti-serveur`. Les sources de l’application et les mesures sont dans le paquet de livraison `sauti-ecoute-1.0.0.zip`.
- Installer le serveur sur un NAS avec un tunnel Cloudflare : scripts et mode d’emploi dans [`serveur/nas/`](serveur/nas/LISEZ-MOI.md).
- Composants tiers et licences : [`LICENCES-TIERS.txt`](LICENCES-TIERS.txt).
