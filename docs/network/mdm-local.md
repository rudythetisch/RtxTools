# MDM local (NanoMDM) — contrôle parental des appareils iOS

MDM auto-hébergé pour verrouiller et restreindre les appareils iOS des enfants, piloté depuis Home Assistant. Il complète la coupure Internet par pfSense ([[network/internet-appareils]]) : le MDM agit sur l'appareil lui-même, même en 4G.

Mis en place le 2026-11-28. Pilote : iPad 5 de Cyril. iPhones de Tristan et Elias : pas encore (il faudra les superviser, donc les effacer).

## Ce que ça fait / ne fait pas

| Fonction | État | Comment |
|---|---|---|
| Verrouiller l'appareil (écran bloqué avec message) | ✅ | Mode Perdu (`EnableLostMode`), appareil supervisé. Le code de l'enfant ne le déverrouille pas |
| Débloquer à distance | ✅ | `DisableLostMode`. iOS redemande ensuite le code (pas Touch ID) : règle iOS, non contournable |
| Masquer des apps | ✅ | Profil de restrictions (`blacklistedAppBundleIDs`), non retirable par l'enfant |
| Temps d'écran par sessions, quota journalier, +15/+30/+60 | ✅ | Home Assistant (compte le temps de session, pas le temps d'écran réel). Hors session : mode réduit |
| Icône « Mon temps » sur l'appareil (temps restant + Commencer/Arrêter, sans app ni compte HA) | ✅ | Web Clip non supprimable (MDM) → `portail.py` (LXC 123, :8082) → webhook HA |
| Demander plus de temps depuis l'appareil, le parent choisit la durée (+15/+30/+1 h/autre) ou refuse depuis la notification | ✅ (à déployer) | Portail → webhook HA → notification actionnable à Rudy → `script.temps_ecran_ajouter` |
| Mode réduit (seules quelques apps essentielles) | ✅ | Profil `be.tixhon.mdm.restrictions.reduit` (`whitelistedAppBundleIDs`) installé/retiré par HA |
| Alerte si le profil MDM est retiré | ✅ | Webhook NanoMDM → HA : notification + coupure Internet |
| Mesurer le temps d'écran réel | ❌ | Apple ne le donne à aucun MDM (seulement à Temps d'écran / Partage familial) |
| Empêcher le retrait du profil MDM | ❌ | Réservé aux appareils inscrits via Apple Business/School Manager. Compensé par l'alerte |
| Installer une app silencieusement | ❌ | Pas de VPP : `InstallApplication` demande confirmation avec l'identifiant Apple de l'enfant |

## Architecture

```
Home Assistant (VM 100)                      iPad / iPhone (supervisé)
  rest_command.nanomdm_commande                    ▲   │
        │ PUT /v1/enqueue/<UDID> (LAN, clé API)    │   │ HTTPS mdm.tixhon.be/mdm
        ▼                                          │   ▼ (check-in, réponses, signées)
  NanoMDM (LXC 123, :9000) ── push ──▶ APNs Apple ─┘  NPM (LXC 105, .11) ──▶ NanoMDM :9000
        │                                               └─ /scep ──▶ SCEP :8080 (identité appareil)
        └── webhook (événements) ──▶ HA automation mdm_evenements
```

- La commande part de HA vers l'API NanoMDM (LAN uniquement), NanoMDM envoie un push APNs, l'appareil se réveille et vient chercher la commande sur `https://mdm.tixhon.be/mdm`. Aller-retour mesuré : ~1 s.
- `mdm.tixhon.be` n'existe qu'en DNS interne (réécriture AdGuard `*.tixhon.be` → NPM). Pas d'enregistrement Cloudflare ni de route tunnel : le MDM ne fonctionne que sur le Wi-Fi de la maison (un appareil en 4G reçoit le push mais ne peut récupérer la commande qu'une fois rentré). À revoir si besoin hors maison.
- pfSense laisse passer APNs (TCP 5223 vers 17.0.0.0/8) pour l'alias `ENFANTS_MDM`, même quand l'appareil est coupé d'Internet : un appareil coupé reste pilotable.

## Composants

| Élément | Valeur |
|---|---|
| LXC | 123 `mdm`, Debian 12, 1 cœur / 1 Go / swap 512 Mo, 8 Go (local-lvm), non privilégié, `nesting=1,keyctl=1`, `onboot`, `vmbr1` |
| IP | 192.168.10.34/24 statique (hors plage DHCP .200–.250). SSH root : clés du Mac mini et du MacBook Pro |
| Kit | `/opt/mdm-pilote` (copie sans secrets : `scripts/mdm-pilote/`) |
| Conteneurs | `mdm-scep` (scepserver MicroMDM compilé depuis les sources, :8080, certificats appareils 10 ans) ; `mdm-nanomdm` (`ghcr.io/micromdm/nanomdm:0.9.0` épinglée — les tags n'ont pas de « v », stockage `filekv`, `-webhook-url`) |
| CA SCEP | « MDM Maison CA », 20 ans, `data/scep-depot/` (créée par `init.sh`) |
| Push APNs | via mdmcert.download + identifiant Apple de Rudy. **Expire le 2027-11-28**. Topic `com.apple.mgmt.External.a19b91e4-…` (`PUSH_TOPIC` du `.env`) |
| NPM | proxy host 47 `mdm.tixhon.be` → `:9000`, location `/scep` → `:8080`, cert wildcard 57, `ssl_forced=false`, advanced `location /v1/ { return 403; }` |
| pfSense | alias `ENFANTS_MDM` (id 2) + règle LAN pass TCP → 17.0.0.0/8:5223 juste avant « Bloquer Internet appareils » |
| Sauvegarde | vzdump quotidien 03:00 (`all 1`) + offsite hebdo pCloud. `data/` (CA, base, certificat push) est indispensable : sans lui, réinscrire tous les appareils |

### Fichiers du kit (`/opt/mdm-pilote`)

| Fichier | Rôle |
|---|---|
| `docker-compose.yml`, `scep/Dockerfile`, `init.sh` | Serveur (init.sh = création unique de la CA) |
| `.env` (chmod 600, hors git) | `SCEP_CHALLENGE`, `NANOMDM_API_KEY`, `PUSH_TOPIC`, `NANOMDM_WEBHOOK_URL`, `PORTAIL_URL_TOKEN`, `PORTAIL_CLE_HA`, `HA_WEBHOOK_BASCULER`, `HA_WEBHOOK_DEMANDE` |
| `make-enroll-profile.py` | Génère `profiles/enroll.mobileconfig` (SCEP + MDM, `SignMessage`, `CheckOutWhenRemoved`) |
| `serve-profile.py` | Sert le profil d'inscription sur le LAN (temporaire, voir procédure) |
| `make-restrictions.py` | Génère `profiles/restrictions-base.mobileconfig` (apps masquées + protections) et `profiles/restrictions-reduit.mobileconfig` (mode réduit) |
| `mdmcmd.py` | Envoie une commande JSON à un UDID et affiche la réponse de l'appareil |
| `portail.py` (service systemd `mdm-portail`, port 8082) | Page « Mon temps » ouverte par l'icône : `GET /<appareil>?k=<PORTAIL_URL_TOKEN>`, bouton → webhook HA `HA_WEBHOOK_BASCULER`, HA pousse l'état sur `POST /etat` (en-tête `X-Cle`). Demande de temps : `POST /<appareil>/demander`, réponse de HA sur `POST /reponse`. Aucun jeton HA stocké. État dans `data/portail-etat.json`, demandes dans `data/portail-demandes.json` |
| `reconcilier.py` (timer systemd `mdm-reconcilier`, toutes les 5 min) | Vérifie que le profil mode réduit est présent sur l'appareil si et seulement si le mode sessions est actif sans session en cours (état poussé par HA dans `data/portail-etat.json`), via `ProfileList`, et corrige (Install/Remove). Retire de la file NanoMDM les Install/RemoveProfile refusés `NotNow` (appareil verrouillé) pour éviter un rejeu tardif au mauvais moment |
| `make-webclip.py <appareil>` | Génère `profiles/webclip-<appareil>.mobileconfig` (icône « Mon temps », `IsRemovable` false, plein écran, icône PNG générée) |

### Appareils

| Appareil | UDID | IP / MAC | Supervisé | Inscrit |
|---|---|---|---|---|
| iPad 5 Cyril (iOS 16.7.16, n° F9GTT2SHHLFC) | `c13bcaeb74adfff09b2bead35a27d64591aed05f` | .96 / `78:7b:8a:00:cc:94` (MAC matérielle, adresse privée désactivée) | ✅ | ✅ 2026-11-28 |
| iPhone Xs Tristan | — | .97 | ❌ | ❌ |
| iPhone 14 Pro Elias | — | .99 | ❌ | ❌ |

## Utilisation au quotidien (Home Assistant)

Accueil → tuile « Contrôle parental » (résumé : appareils coupés, iPad verrouillé, session en cours) → vue **`/lovelace/controle-parental`**, une seule vue (YAML : [scripts/home-assistant/dashboard-controle-parental.yaml](../../scripts/home-assistant/dashboard-controle-parental.yaml)) :

- **Carte « Réglages généraux »** : « Tout couper » / « Tout rétablir » (Internet, 5 appareils), interrupteur « Mode sessions », quotas par jour.
- **Carte iPad Cyril** : état (« 🔒 Verrouillé », « ▶ Session » ou « ⏸ Mode réduit », temps restant, Internet). Ligne 1 : « Session » / « Fin de session », « +15 », « +30 », « +60 ». Ligne 2 : « Verrouiller » / « Débloquer » (mode Perdu immédiat), « Couper Internet » / « Rétablir Internet ». Pas de minuteur : les sessions le remplacent.
- **Carte « 🙋 Demande de temps en attente »** (orange, sous la carte iPad, visible seulement si `input_text.temps_ecran_ipad_cyril_demande` n'est pas vide) : secours si la notification a disparu. « +15 min », « +30 min », « +1 h », « Refuser », ou une autre durée (`input_number.temps_ecran_demande_autre`) puis « Donner » ; tout passe par `script.temps_ecran_repondre_demande`.
- **Cartes iPhone Elias, iPhone Tristan, Apple TV, Switch** : état Internet (« ⏱ jusqu'à HH:MM » si minuteur), minuteurs 30 min / 1 h / 2 h et « Couper / Rétablir Internet ». Les iPhones perdront leurs minuteurs quand ils passeront au MDM, comme l'iPad.

### Temps d'écran par sessions

- **Icône « Mon temps »** sur l'écran d'accueil de l'appareil : l'enfant voit son temps restant et lance / arrête lui-même sa session (quotas appliqués : sans temps restant le bouton est grisé). Fonctionne aussi en mode réduit : une icône web passe par Safari, donc le mode réduit autorise `com.apple.webapp` et `com.apple.mobilesafari`, avec un filtre web (`com.apple.webcontent-filter`, `WhitelistedBookmarks`) qui n'ouvre que `http://192.168.10.34:8082/`. Sans Safari autorisé, iOS masque l'icône (constaté le 2026-11-28). Testé : Arrêter puis Commencer depuis l'icône, y compris en mode réduit. Dans HA, le tableau de bord « Mon temps d'écran » (`/temps-cyril`) offre la même chose.
- Mode sessions **ON** : hors session, l'appareil est en **mode réduit** : seules Réglages, Horloge, Appareil photo, Photos, Messages, FaceTime, Musique, Météo, Localiser, Téléphone et Home Assistant restent visibles (liste `AUTORISEES_REDUIT` de `make-restrictions.py`). Un adulte lance la session depuis HA.
- Session : le mode réduit (et un éventuel mode Perdu) est retiré, +1 min utilisée par minute. À 5 min : bandeau orange « Plus que 5 minutes » sur la page « Mon temps » et notification aux parents (l'app HA n'est pas installée sur l'iPad : la notification `notify.mobile_app_ipad_gen_5` ne sert que si elle l'est un jour). À 0 : retour en mode réduit et notification à Rudy. Le mode Perdu (écran bloqué) reste manuel (« Verrouiller »).
- **Demander plus de temps** (depuis l'icône, quand le mode sessions est actif) : bouton « 🙋 Demander du temps » sous le bouton principal ; l'enfant ne choisit pas la durée. Rudy reçoit une notification avec « +30 min », « +1 heure », « +15 min », « Autre durée… » (minutes tapées dans la notification, 1 à 480) et « Refuser ». Le temps choisi est ajouté (comme les boutons +15/+30/+60 de HA) et la page affiche « ✅ Demande acceptée : +N min » ; refuser affiche « ❌ Demande refusée ». ⚠️ Sur iPhone, les boutons n'apparaissent qu'en **appui long** sur la notification (ou balayage à gauche → Options) ; un appui simple ouvre la vue `controle-parental` de HA, où la carte « Demande en attente » (visible si `input_text.temps_ecran_<appareil>_demande` n'est pas vide) offre les mêmes choix via `script.temps_ecran_repondre_demande`. Garde-fous (dans `portail.py`) : une seule demande en attente, 30 s de pause après un refus, expiration sans réponse après 30 min. Pas de limite du nombre de demandes (choix de Rudy). L'enfant peut annuler sa demande en attente (« Annuler ma demande ») : la notification est retirée du téléphone de Rudy et le bouton « Demander du temps » revient aussitôt. Automation `temps_ecran_portail_demande` : [scripts/home-assistant/temps-ecran-demande.yaml](../../scripts/home-assistant/temps-ecran-demande.yaml).
- Session demandée sans temps restant : refusée, notification « ⏳ Plus de temps » → ajouter du temps puis relancer.
- Quotas communs : lundi 1 h 30, mardi 0, mercredi 2 h 30, jeudi 1 h 30, vendredi 0, **week-end 4 h partagées** samedi + dimanche.
- Temps ajouté (+15/+30/+60) : valable le jour même (le week-end entier le samedi/dimanche).
- Remise à zéro (utilisé + ajouté) chaque nuit à 00:00, sauf dans la nuit de samedi à dimanche.

### Arrêt des sessions sur inactivité (2026-11-29)

Une session lancée puis oubliée (iPad posé, écran éteint) consommait tout le quota. Automation `temps_ecran_garde_fous`, chaque minute (à :30) pendant une session, mode sessions actif :

- HA lit le trafic de l'iPad dans pfSense (`sensor.ipad_cyril_trafic_pf` = somme des `bytes_total` des états pf dont l'iPad est la source, rest sensor avec le compte `ha-appletv`, forcé à jour chaque minute). Si l'augmentation reste sous le **seuil (20 Ko/min)** pendant **10 min** consécutives : arrêt comme le bouton Arrêter (mode réduit, temps restant conservé) + notification à Rudy « Session de Cyril arrêtée (inactivité) ».
- **Réglages** (carte Réglages généraux du dashboard Contrôle parental, 0 = désactivé) : `input_number.temps_ecran_inactivite_min` (10), `input_number.temps_ecran_seuil_activite_ko` (20). Compteurs : `input_number.temps_ecran_ipad_cyril_{session_min,inactif_min,trafic_prec}` (remis à zéro au début de chaque session).
- **Page « Mon temps »** : ligne discrète « La session s'arrête après 10 min sans activité. » (valeur poussée par HA dans `rest_command.portail_etat`).
- **Pas de durée max par session** : un plafond d'1 h a été essayé puis retiré le même jour à la demande de Rudy (coupure sèche d'une partie en cours, inutile avec le quota).
- **Mesure du seuil (29/11, iPad verrouillé, mode réduit)** : 1 seul état pf (APNs, `17.x:5223`), variation du total de −9,6 Ko à +0,5 Ko par minute (les baisses = états qui se ferment, comptées 0). Au déverrouillage par une session : ~+82 Ko la première minute. Seuil retenu : 20 Ko/min, soit 40× le bruit de fond au repos ; toute navigation, vidéo ou jeu en ligne le dépasse largement. Mesure en usage réel à faire quand Cyril utilise l'iPad (graphe de `sensor.ipad_cyril_trafic_pf`), pour ajuster si besoin.
- **Limites** : un jeu ou une app **hors ligne** ne génère pas de trafic → session arrêtée après 10 min (relancer la session, ou monter le délai). Une vidéo en pause aussi. L'iPad en 4G n'est pas vu par pfSense (sans objet pour l'iPad Wi-Fi). Si pfSense ne répond pas, la minute n'est pas comptée comme inactive.
- **Coupure = fermeture du jeu** : à l'arrêt d'une session (inactivité ou quota à 0), le mode réduit retire l'app et iOS la ferme ; la partie non sauvegardée est perdue. L'avertissement « Plus que 5 minutes ! » arrive en notification sur l'iPad (app HA connectée avec le compte de Cyril, voir ci-dessous), en plus de la page « Mon temps » et de l'iPhone de Rudy.
- **Test (29/11, délai réduit à 2 min puis restauré)** : arrêt après 3 min (1re minute active : trafic du déverrouillage), retour en mode réduit, notification envoyée.

### Comptes HA des enfants (2026-11-29)

- Comptes créés par Rudy : Cyril (`ctixhon`), Tristan (`ttixhon`), Elias (`etixhon`), non administrateurs, connexion limitée au réseau local. Mots de passe dans Vaultwarden.
- L'app HA de l'iPad (restaurée par iCloud) est connectée avec `ctixhon` : appareil « iPad de Cyril », service `notify.mobile_app_ipad_de_cyril` (utilisé par `temps_ecran_decompte` et les automations des minuteurs Internet). L'ancienne inscription « iPad de Rudy » (`notify.mobile_app_ipad_gen_5`, compte admin de Rudy) a été supprimée.
- Les vues des tableaux de bord « RTX Dashboard » et « Maison Pontillas » ont `visible` limité à Rudy et Céline : un enfant connecté ne voit que « Mon temps d'écran » (`/temps-cyril`). Ce n'est pas une permission stricte (HA n'en a pas par entité), mais il ne voit ni le contrôle parental ni la maison. Sauvegarde de l'ancienne config : `~/Documents/ha-lovelace-backup-20261129.json` sur le Mac mini.
- Pour un nouvel enfant : connecter l'app HA de son appareil avec son compte, puis remplacer le service `notify.mobile_app_…` dans la table `cible` de `temps_ecran_decompte`.

### Entités et scripts HA

| Entité | Rôle |
|---|---|
| `rest_command.nanomdm_commande` | Envoie une commande (udid, request_type, message) à NanoMDM. Clé : `nanomdm_api_key` dans `secrets.yaml` |
| `script.mdm_mode_perdu` (appareil, verrouiller, message) | Mode Perdu on/off, notifie Rudy en cas d'échec, met à jour `input_boolean.mdm_<appareil>_verrouille` |
| `switch.verrouillage_ipad_cyril` | Interrupteur du mode Perdu |
| `script.mdm_mode_reduit` (appareil, actif) | Installe / retire le profil mode réduit (base64 dans la variable `profil_b64`, à recopier si le profil change), met à jour `input_boolean.mdm_<appareil>_reduit` |
| `script.temps_ecran_session` (appareil, demarrer), `script.temps_ecran_basculer`, `script.temps_ecran_ajouter` (appareil, minutes) | Sessions et temps ajouté |
| `input_boolean.temps_ecran_actif`, `input_boolean.temps_ecran_<appareil>_session` | Mode sessions, session en cours |
| `input_number.temps_ecran_quota_{lundi…vendredi,weekend}`, `input_number.temps_ecran_<appareil>_{utilise,bonus}` | Quotas et compteurs (minutes) |
| `sensor.temps_d_ecran_quota_du_jour`, `sensor.<appareil>_temps_restant` | Calculés |
| Automations `temps_ecran_decompte`, `temps_ecran_minuit`, `temps_ecran_activation` | Décompte chaque minute, remise à zéro, activation |
| Automation `temps_ecran_garde_fous`, `sensor.ipad_cyril_trafic_pf` | Arrêt sur inactivité réseau |
| Automations `temps_ecran_portail_basculer` (webhook du portail, LAN) et `temps_ecran_portail_etat` (pousse restant/session/actif via `rest_command.portail_etat` à chaque changement, au démarrage, toutes les 5 min) | Icône « Mon temps » |
| Automation `temps_ecran_portail_demande` (webhook du portail, LAN) + `rest_command.portail_reponse` | Demande de temps → notification actionnable → temps ajouté, réponse affichée sur la page |
| Automation `mdm_evenements` (webhook, LAN, POST) | `mdm.CheckOut` → notification + coupure Internet ; commande HA refusée → notification |

YAML (rest_command, input_boolean, input_number, template) : [scripts/home-assistant/mdm.yaml](../../scripts/home-assistant/mdm.yaml), dans `/config/configuration.yaml`. Scripts, automations et dashboard sont créés via l'API (pas dans le dépôt, décrits ici).

## Procédures

### Envoyer une commande à la main

```bash
ssh root@192.168.10.34
cd /opt/mdm-pilote
./mdmcmd.py <UDID> '{"RequestType":"DeviceInformation","Queries":["OSVersion","BatteryLevel","IsSupervised"]}'
./mdmcmd.py <UDID> '{"RequestType":"InstalledApplicationList"}'
./mdmcmd.py <UDID> '{"RequestType":"InstallProfile"}' --profile profiles/restrictions-base.mobileconfig
./mdmcmd.py <UDID> '{"RequestType":"RemoveProfile","Identifier":"be.tixhon.mdm.restrictions.base"}'
```

### Modifier les apps masquées

Éditer la liste `MASQUEES` (ou `AUTORISEES_REDUIT` pour le mode réduit) dans `make-restrictions.py`, puis `python3 make-restrictions.py` et renvoyer `InstallProfile` (même identifiant : le profil est remplacé). Pour le mode réduit, recopier aussi `base64 -w0 profiles/restrictions-reduit.mobileconfig` dans la variable `profil_b64` de `script.mdm_mode_reduit`. Bundle IDs des apps tierces : `InstalledApplicationList`.

### Ajouter un appareil (iPhone de Tristan ou d'Elias)

1. **Sauvegarde iCloud** de l'appareil, puis désactiver « Localiser ».
2. **Superviser** avec Apple Configurator (MacBook Pro, câble USB) : Préparer → Configuration manuelle → ☑ Superviser (☐ Apple School/Business, jumelage autorisé) → « Ne pas s'inscrire à un service de gestion » → écran de connexion Apple Business : champs vides, « Suivant » gris → organisation existante « Maison Tixhon » → Préparer (**efface l'appareil**).
3. Assistant de configuration, restauration iCloud (identifiant de l'enfant). Wi-Fi maison : **désactiver l'adresse Wi-Fi privée**.
4. **Inscription** : sur le LXC, `python3 make-enroll-profile.py`, puis `systemd-run --unit=mdm-profile-share --property=RuntimeMaxSec=3h /usr/bin/python3 /opt/mdm-pilote/serve-profile.py`. Télécharger `http://192.168.10.34:8081/enroll.mobileconfig` sur le Mac, le glisser sur l'appareil dans Configurator, valider dans Réglages → Profil téléchargé. Arrêter ensuite : `systemctl stop mdm-profile-share` (le fichier contient le secret SCEP).
5. Récupérer l'UDID dans les logs (`docker logs mdm-nanomdm | grep Authenticate`), installer les restrictions (`InstallProfile`). Icône « Mon temps » : ajouter l'appareil dans `APPAREILS` de `portail.py` (prénom affiché), `python3 make-webclip.py <appareil>`, `InstallProfile` du webclip, `systemctl restart mdm-portail`. L'icône arrive en dernière page : la glisser une fois à la main dans le Dock (choix du 2026-11-28 : pas de disposition d'écran imposée par le MDM, pour laisser l'enfant ranger ses icônes ; Dock de l'iPad de Cyril : Mon temps, Musique, YouTube Kids).
6. **Réseau** : mettre la MAC matérielle dans la réservation DHCP pfSense, ajouter l'IP dans l'alias `ENFANTS_MDM` (+ apply). Si Kea garde l'ancienne IP : voir dépannage.
7. **HA** : ajouter l'appareil dans les tables `appareils` de `script.mdm_mode_perdu`, `script.temps_ecran_session` et de l'automation `mdm_evenements`, dans `APPAREILS` des automations `temps_ecran_*` (dont `temps_ecran_portail_*` et la table `appareils` de `temps_ecran_portail_demande`, avec les entités déclencheuses de `temps_ecran_portail_etat`), dans les sélecteurs des scripts ; créer `input_boolean.mdm_<app>_verrouille`, `input_boolean.temps_ecran_<app>_session`, `input_number.temps_ecran_<app>_{utilise,bonus}`, le sensor `<app>_temps_restant`, un switch de verrouillage ; adapter sa carte dans la vue « Contrôle parental » (même modèle que la carte iPad Cyril, YAML dans le dépôt).

### Déployer la demande de temps (RtxTools #12)

1. HA : ajouter `rest_command.portail_reponse` (voir [mdm.yaml](../../scripts/home-assistant/mdm.yaml)), recharger les Commandes REST.
2. HA : créer l'automation de [temps-ecran-demande.yaml](../../scripts/home-assistant/temps-ecran-demande.yaml) avec un `webhook_id` aléatoire et les bons services dans la liste `parents`.
3. LXC 123 : copier `portail.py` dans `/opt/mdm-pilote`, ajouter `HA_WEBHOOK_DEMANDE=http://192.168.10.10:8123/api/webhook/<id>` au `.env`, `systemctl restart mdm-portail`.
4. Test : depuis l'icône, « Demander du temps » → notification → « +30 min » (puis une autre fois « Autre durée… ») → le temps restant augmente et la page affiche « Demande acceptée ».

### Notifier aussi Céline (Android Samsung, 2026-12-02)

La demande de temps part vers tous les téléphones de la liste `parents` de l'automation `temps_ecran_portail_demande` (`{service, os}`). Le premier parent qui répond l'emporte ; la notification est ensuite retirée chez l'autre (`clear_notification` avec le tag de la demande). Sur Android, la notification n'a que 3 boutons (**+30 min**, **Autre durée…** avec saisie des minutes, **Refuser**) ; un appui simple ouvre la vue Contrôle parental (carte « Demande en attente », avec +15 / +1 h).

1. Samsung A54 de Céline : l'app **Home Assistant** est déjà connectée (appareil `SM-A546B`, `device_tracker.sm_a546b`, rattaché à `person.celine`), service `notify.mobile_app_sm_a546b`. Conseillé : batterie de l'app sur « Non restreinte » (Paramètres → Applications → Home Assistant → Batterie), sinon Samsung peut retarder les notifications.
2. Vérifier le service dans Outils de développement → Actions (« mobile_app ») : il suit le nom de l'appareil à l'inscription de l'app, pas le nom affiché dans HA.
3. L'automation contient déjà ce service (`os: android`) : la mettre à jour dans HA à partir du YAML, en gardant le `webhook_id`.
4. Test : « Demander du temps » sur l'iPad → notification sur les deux téléphones → répondre sur l'un, elle disparaît sur l'autre.

**Toutes les autres notifications parents** (plus que 5 min, fin de session, plus de temps, échec du mode Perdu, profil MDM retiré, commande refusée…) passent par le groupe `notify.parents` (iPhone de Rudy + Samsung de Céline), défini dans [mdm.yaml](../../scripts/home-assistant/mdm.yaml) (bloc `notify`, redémarrage de HA requis). Dans les scripts `mdm_*` et les automations `temps_ecran_*` / `mdm_evenements`, remplacer `notify.mobile_app_iphone_17_pro_max_de_tisch` par `notify.parents`. Ne pas toucher aux notifications vers l'iPad de Cyril (`notify.mobile_app_ipad_de_cyril`, table `cible` de `temps_ecran_decompte`).

### Renouveler le certificat push (avant le 2027-11-28)

1. Nouvelle demande signée sur mdmcert.download (même compte), avec une CSR (la clé `push.key` existante peut être réutilisée).
2. https://identity.apple.com/pushcert, **même identifiant Apple**, bouton **« Renew »** sur le certificat existant (pas « Create » : un nouveau topic obligerait à réinscrire tous les appareils).
3. `cat MDM_…_Certificate.pem push.key | ssh root@192.168.10.34 'cd /opt/mdm-pilote && . ./.env && curl -s -T - -u nanomdm:$NANOMDM_API_KEY http://127.0.0.1:9000/v1/pushcert'` : vérifier que le topic renvoyé est identique.

### Identité de supervision

Elle n'existe que dans le trousseau du MacBook Pro. L'exporter (Configurator → Réglages → Organisations → « Maison Tixhon » → Exporter l'identité de supervision, .p12 + mot de passe) dans Vaultwarden. Sans elle, plus d'action de supervision par USB depuis un autre Mac sans effacer les appareils. Le MDM n'en a pas besoin.

### Restaurer le serveur

Restaurer le LXC 123 depuis vzdump. Tant que `data/` est intact (CA, base, certificat push), les appareils continuent sans réinscription. Reconstruction à neuf : kit `scripts/mdm-pilote/` + `.env` (secrets dans Vaultwarden / ancienne sauvegarde), mais une nouvelle CA impose de réinscrire tous les appareils.

## Dépannage et pièges

- **Profil d'inscription refusé « Un profil comportant une entité MDM doit pouvoir être supprimé »** : pas de `PayloadRemovalDisallowed` sur un profil MDM sans Apple Business/School Manager.
- **TLS** : le wildcard `*.tixhon.be` chaîne en ECDSA (ISRG Root X2), refusé silencieusement par iOS < 16. Test : `https://mdm.tixhon.be/scep?operation=GetCACaps` dans Safari sur l'appareil.
- **Aucune trace de l'appareil côté serveur** après installation du profil : réseau de l'appareil, version iOS, ou erreur de profil (demander le message exact). Logs : `docker logs mdm-nanomdm`, `docker logs mdm-scep`, et `/data/logs/proxy-host-47_access.log` dans le LXC 105 (NPM).
- **Configurator : « requiert une interaction de l'utilisateur »** : normal pour un profil MDM, valider dans Réglages de l'appareil.
- **Configurator : fichiers grisés** dans la fenêtre d'ajout : mauvais menu (Apps au lieu de Profils). Glisser le `.mobileconfig` sur la vignette de l'appareil.
- **L'effacement change la MAC** (nouvelle adresse privée) : l'appareil quitte sa réservation DHCP, donc la coupure Internet HA et l'exception APNs ne le visent plus. Désactiver l'adresse Wi-Fi privée et mettre la MAC matérielle dans la réservation.
- **Kea garde l'ancienne IP** : un hôte réservé a un bail de 24 h ; Kea ne donne pas une IP réservée encore louée à une autre MAC. Pas de suppression dans la GUI pfSense 2.7.2 ni avec le compte API `claude` (403), socket root-only en SSH `rtixhon`. Solution (compte `rtixhon`, avec accord) : `POST /api/v2/diagnostics/command_prompt` avec `echo '{"command":"lease4-del","arguments":{"ip-address":"<IP>"}}' | nc -U -w 3 /var/run/kea4-ctrl-socket`, puis Wi-Fi off/on sur l'appareil.
- **Message Safari « … car elle est restreinte »** : filtre web de Temps d'écran d'Apple (compte de l'enfant), pas le MDM. Réglages → Famille → enfant → Temps d'écran → Restrictions de contenu → Contenu web.
- **Code « Temps d'écran »** demandé après restauration : réglage du compte de l'enfant (Partage familial), modifiable depuis l'iPhone du parent.
- **Profil non signé (« Non vérifié »)** : normal, sans impact.
- **Infuse** exige iOS 18 : impossible sur l'iPad 5 (iOS 16.7).
- **Mode réduit absent alors que HA le croit actif (incident du 2026-11-29)** : une commande `InstallProfile` envoyée pendant que l'iPad est verrouillé reçoit `NotNow` ; NanoMDM la garde en file (`.queueitem.next`) mais l'iPad ne l'a pas reprise (encore `NotNow` 1 h plus tard). HA, lui, marque `input_boolean.mdm_<appareil>_reduit` à on dès que NanoMDM accepte la commande (sans attendre l'appareil). Résultat : iPad sans mode réduit hors session. Correctif : `reconcilier.py` toutes les 5 min. Vérifier à la main : `mdmcmd.py <UDID> '{"RequestType":"ProfileList"}'` (le rapport complet est dans le dernier `.queueitem.report` du dossier de file). L'API NanoMDM 0.9 n'a pas de suppression de file : on retire les fichiers `<udid>.<uuid>.queueitem.*`.
- **Templates HA** : `range()` limité à 100 000 valeurs (bac à sable), et les données `perform-action` des puces Mushroom ne sont pas rendues comme templates (d'où `script.temps_ecran_basculer`).

## Historique

- 2026-11-28 : LXC 123, NanoMDM + SCEP, NPM, alias et règle APNs pfSense. Certificat push. Supervision et inscription de l'iPad de Cyril, tests mode Perdu (aussi Internet coupé). Intégration HA (mode Perdu, webhook, dashboard). Restrictions de base (27 apps Apple masquées, effacement et profils interdits). Temps d'écran par sessions (quota journalier, +temps, mode réduit hors session), activé par l'interrupteur général. Test quota → 0 → mode réduit réussi. Icône « Mon temps » (portail LAN) et tableau de bord HA « Mon temps d'écran ». ⚠️ L'app HA de l'iPad est connectée avec le compte admin de Rudy : créer un compte Cyril non admin (à faire par Rudy). Réservation DHCP .96 corrigée (nouvelle MAC) et bail Kea supprimé.
- 2026-11-28 : demande de temps depuis l'icône « Mon temps » (RtxTools #12) : code et doc, déploiement à faire.
- 2026-11-29 : arrêt des sessions après 10 min sans activité réseau (mesurée via pfSense), réglable dans HA, rappel sur la page « Mon temps ». Durée max 1 h essayée puis retirée.
- 2026-11-29 : incident mode réduit absent hors session (InstallProfile `NotNow` sur iPad verrouillé à la fin du test de l'arrêt sur inactivité), profil réinstallé, vérification périodique `reconcilier.py` (toutes les 5 min).
- 2026-12-02 : la demande de temps notifie aussi Céline (Android Samsung, 3 boutons), liste `parents` dans l'automation ; notification retirée chez l'autre parent après réponse. Service de Céline : `notify.mobile_app_sm_a546b`. Groupe `notify.parents` pour toutes les autres notifications parents.
