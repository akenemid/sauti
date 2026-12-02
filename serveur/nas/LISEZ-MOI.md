# Sauti — installer le moteur vocal privé sur un NAS

Le moteur tourne sur le NAS dans Docker. Un tunnel Cloudflare lui donne son adresse `https` : aucun port à ouvrir sur le NAS ni sur la box.

| Fichier | Rôle |
|---|---|
| `installer-sauti.sh` | Vérifie le NAS, installe et démarre les deux conteneurs, essaie le moteur sur une vraie voix, écrit un bilan. |
| `verifier-sauti.sh` | Donne l’état du moteur et du tunnel. |
| `mettre-a-jour-sauti.sh` | Met à jour les deux conteneurs (les modèles sont conservés). |
| `desinstaller-sauti.sh` | Retire les conteneurs. |
| `docker-compose.yml` | Variante sans script : à coller dans Container Manager > Projet. |

## Avant de commencer

- NAS avec Docker (Synology : paquet **Container Manager**, DSM 7.2 ou plus), processeur 64 bits, 2 Go de mémoire au minimum, 4 Go conseillés.
- Un domaine géré dans Cloudflare.

## 1. Créer le tunnel dans Cloudflare

1. Tableau de bord Cloudflare : **Networking > Tunnels > Create Tunnel**, nom `sauti`.
2. À l’étape d’installation, choisir **Docker** : la commande affichée se termine par `--token eyJ…`. Copier la longue chaîne qui suit `--token` : c’est le **jeton du tunnel**.
3. Dans le tunnel, onglet **Routes > Add route > Published application** : sous-domaine `sauti`, votre domaine, **Service URL** `http://sauti:7860`.

## 2. Lancer l’installation sur le NAS

### Sans SSH (Synology)

**Panneau de configuration > Planificateur de tâches > Créer > Tâche planifiée > Script défini par l’utilisateur.**

- Onglet **Général** : nom `Installer Sauti`, utilisateur **root**, décocher « Activé ».
- Onglet **Paramètres de la tâche**, zone **Commande à exécuter** : coller les deux lignes ci-dessous en remplaçant les deux valeurs.

```sh
curl -fsSL https://raw.githubusercontent.com/akenemid/sauti/main/serveur/nas/installer-sauti.sh -o /tmp/installer-sauti.sh
TUNNEL_TOKEN="COLLEZ_ICI_LE_JETON_DU_TUNNEL" ADRESSE="https://sauti.votre-domaine" sh /tmp/installer-sauti.sh
```

Valider, sélectionner la tâche, puis **Exécuter**. Le premier lancement télécharge 1 Go de modèle : compter de 5 à 30 minutes selon la connexion.

Le bilan s’écrit dans le dossier partagé `docker`, sous `sauti/rapport-installation.txt` (File Station). Il donne l’adresse et le **jeton d’accès** à saisir dans l’application.

### Avec SSH

```sh
sudo TUNNEL_TOKEN="…" ADRESSE="https://sauti.votre-domaine" sh installer-sauti.sh
```

Lancé sans valeurs dans un terminal, le script les demande.

## 3. Relier l’application

Dans Sauti (<https://akenemid.github.io/sauti/>), onglet **Réglages**, rubrique **Serveur Sauti** : saisir l’adresse et le jeton d’accès du bilan, puis **Tester**.

## Réglages possibles

| Variable | Valeurs | Effet |
|---|---|---|
| `SAUTI_ASR` | `auto` (défaut), `1b`, `300m` | `auto` prend `1b` à partir de 3,5 Go de mémoire, sinon `300m`. |
| `SAUTI_TOKEN` | texte d’au moins 16 caractères | Jeton d’accès. Vide : le script en crée un et le conserve d’une installation à l’autre. |
| `DOSSIER` | chemin | Dossier d’installation. Vide : `docker/sauti` sur le premier volume. |

## En cas de souci

- **Le bilan signale le tunnel non relié** : le jeton du tunnel est incomplet. Le recopier depuis Cloudflare et relancer.
- **L’adresse publique ne répond pas** : vérifier la route du tunnel (Service URL `http://sauti:7860`).
- **« Tester » échoue dans l’application alors que le bilan est bon** : vérifier dans Cloudflare qu’aucune règle de sécurité (pare-feu, protection contre les robots) ne bloque ce sous-domaine, puis communiquer le message affiché par l’application.
- **Le NAS répond lentement** : relancer avec `SAUTI_ASR=300m`.
- État à tout moment : `sudo sh verifier-sauti.sh`.

## Ce qui a été vérifié

Les quatre scripts ont été exécutés de bout en bout sur une machine Linux avec Docker (installation, réinstallation, contrôle, mise à jour, retrait), y compris l’essai sur une vraie voix et le cas d’un jeton de tunnel erroné. Ils n’ont pas été exécutés sur un NAS Synology ni avec un vrai tunnel Cloudflare.
