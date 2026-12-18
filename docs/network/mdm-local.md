# MDM local (NanoMDM) — contrôle parental des appareils iOS

MDM auto-hébergé pour verrouiller et restreindre les appareils iOS des enfants, piloté depuis Home Assistant. Il complète la coupure Internet par pfSense ([[network/internet-appareils]]) : le MDM agit sur l'appareil lui-même, même en 4G.

Mis en place le 2026-11-28. Pilote : iPad 5 de Cyril. iPhone Xs de Tristan ajouté le 2026-12-05 (variante iPhone, voir [plus bas](#iphone-xs-de-tristan-2026-12-05)). iPhone 14 Pro d'Elias ajouté le 2026-12-06 (même modèle que Tristan, avec un mode réduit propre à l'appareil).

## Ce que ça fait / ne fait pas

| Fonction | État | Comment |
|---|---|---|
| Verrouiller l'appareil (écran bloqué avec message) | ✅ | Mode Perdu (`EnableLostMode`), appareil supervisé. Le code de l'enfant ne le déverrouille pas |
| Débloquer à distance | ✅ | `DisableLostMode`. iOS redemande ensuite le code (pas Touch ID) : règle iOS, non contournable |
| Masquer des apps | ✅ | Profil de restrictions (`blacklistedAppBundleIDs`), non retirable par l'enfant |
| Temps d'écran par sessions, quota journalier, +15/+30/+60 | ✅ | Home Assistant (compte le temps de session, pas le temps d'écran réel). Hors session : mode réduit |
| Icône « Mon temps » sur l'appareil (temps restant + Commencer/Arrêter, sans app ni compte HA) | ✅ | Web Clip non supprimable (MDM) → `portail.py` (LXC 123, :8082) → webhook HA |
| Demander plus de temps depuis l'appareil, le parent choisit la durée (+15/+30/+1 h/autre) ou refuse depuis la notification | ✅ (à déployer) | Portail → webhook HA → notification actionnable à Rudy → `script.temps_ecran_ajouter` |
| Retirer du temps joué ailleurs (Switch…) : −15/−30/−60/autre, réservé aux parents | ✅ (à déployer) | `script.temps_ecran_retirer` (appareil, minutes ou autre) : ajoute au temps utilisé, jamais sous 0, arrête la session si le solde tombe à 0, notifie les parents. Voir [temps-ecran-retirer.yaml](../../scripts/home-assistant/temps-ecran-retirer.yaml) |
| Ajouter une durée libre à un enfant à tout moment, sans demande de sa part | ✅ (à déployer) | Page de l'enfant du dashboard : champ « Autre durée à ajouter » + puce « +N min » → `script.temps_ecran_ajouter_autre` → `script.temps_ecran_ajouter`. Voir [temps-ecran-ajouter-libre.yaml](../../scripts/home-assistant/temps-ecran-ajouter-libre.yaml) |
| Résumé hebdomadaire du temps d'écran aux parents (dimanche 20:00) | ✅ (à déployer) | Par enfant : temps décompté par jour face au quota, total de la semaine, temps ajouté, joué ailleurs, sessions, demandes de temps (accordées / refusées / sans suite). `sensor.temps_d_ecran_semaine` relève les compteurs à 23:59, `script.temps_ecran_stats_envoyer` (à la demande, `tester: true` = notification HA seulement), automation `temps_ecran_stats_hebdo`. Voir [temps-ecran-stats.yaml](../../scripts/home-assistant/temps-ecran-stats.yaml) |
| Mode réduit (seules quelques apps essentielles) | ✅ | Profil `be.tixhon.mdm.restrictions.reduit` (`whitelistedAppBundleIDs`) installé/retiré par HA. Apps choisies **par enfant** par un parent sur la page « Apps du mode réduit » (voir [plus bas](#apps-du-mode-réduit-page-parents-2026-12-16)) |
| Pause familiale : tous les appareils des enfants coupés pour 15 min à 4 h, puis remis comme avant | ✅ (à déployer) | HA : mode réduit (MDM) + coupure Internet (sans MDM), sessions arrêtées sans perte de temps. Voir [Pause familiale](#pause-familiale-2026-12-05) |
| Pauses automatiques : jours d'école 08:00 (15 min, sauf lundi) et 19:00 → lendemain 07:00, lundis d'école 07:30 (15 min), samedi 09:20 (15 min), suspendables dans HA | ✅ | Automation `pauses_automatiques` → `script.pause_familiale` avec un motif ; `binary_sensor.jour_d_ecole` (congés FWB). Voir [Pauses automatiques](#pauses-automatiques-2026-12-12) |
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
| pfSense | alias `ENFANTS_MDM` (id 2 : .96 iPad Cyril, .97 iPhone Tristan) + règle LAN pass TCP → 17.0.0.0/8:5223 juste avant « Bloquer Internet appareils » |
| Sauvegarde | vzdump quotidien 03:00 (`all 1`) + offsite hebdo pCloud. `data/` (CA, base, certificat push) est indispensable : sans lui, réinscrire tous les appareils |

### Fichiers du kit (`/opt/mdm-pilote`)

| Fichier | Rôle |
|---|---|
| `docker-compose.yml`, `scep/Dockerfile`, `init.sh` | Serveur (init.sh = création unique de la CA) |
| `.env` (chmod 600, hors git) | `SCEP_CHALLENGE`, `NANOMDM_API_KEY`, `PUSH_TOPIC`, `NANOMDM_WEBHOOK_URL`, `PORTAIL_URL_TOKEN`, `PORTAIL_CLE_HA`, `HA_WEBHOOK_BASCULER`, `HA_WEBHOOK_DEMANDE`, `PARENTS_PIN` (code de la page parents), `ENFANTS_IPS` (optionnel, IP refusées sur la page parents ; défaut .96,.97,.99) |
| `make-enroll-profile.py` | Génère `profiles/enroll.mobileconfig` (SCEP + MDM, `SignMessage`, `CheckOutWhenRemoved`) |
| `serve-profile.py` | Sert le profil d'inscription sur le LAN (temporaire, voir procédure) |
| `make-restrictions.py [appareil]` | Génère les restrictions de base **par appareil** (table `APPAREILS` : apps de `MASQUEES` qui restent visibles) : `profiles/restrictions-base.mobileconfig` (iPad de Cyril, nom historique), `profiles/restrictions-base-<appareil>.mobileconfig` (autres) ; et régénère `profiles/restrictions-reduit-<appareil>.mobileconfig` (mode réduit, via `reduit.py`). Sans argument : tous les appareils |
| `reduit.py` | Mode réduit **par enfant** (2026-12-16) : liste des apps autorisées dans `data/reduit-apps.json` (créée avec la liste historique), profils `profiles/restrictions-reduit-<appareil>.mobileconfig` (`PayloadUUID` dérivé du contenu), envoi Install/RemoveProfile, liste des apps installées (`InstalledApplicationList` → `data/apps-<appareil>.json`). `python3 reduit.py` régénère les profils |
| `mdmcmd.py` | Envoie une commande JSON à un UDID et affiche la réponse de l'appareil |
| `portail.py` (service systemd `mdm-portail`, port 8082) | Page « Mon temps » ouverte par l'icône : `GET /<appareil>?k=<PORTAIL_URL_TOKEN>`, bouton → webhook HA `HA_WEBHOOK_BASCULER`, HA pousse l'état sur `POST /etat` (en-tête `X-Cle`). Demande de temps : `POST /<appareil>/demander`, réponse de HA sur `POST /reponse`. Page parents `GET /parents` (apps du mode réduit) et `POST /reduit` (HA : installer / retirer le mode réduit). Aucun jeton HA stocké. État dans `data/portail-etat.json`, demandes dans `data/portail-demandes.json` |
| `reconcilier.py` (timer systemd `mdm-reconcilier`, toutes les 5 min) | Vérifie que le profil mode réduit est présent sur l'appareil si et seulement si le mode sessions est actif sans session en cours (état poussé par HA dans `data/portail-etat.json`), via `ProfileList`, et corrige (Install/Remove). Réinstalle aussi le profil s'il n'est pas la version actuelle (`PayloadUUID` différent, liste modifiée par un parent). Retire de la file NanoMDM les Install/RemoveProfile **du mode réduit** refusés `NotNow` (appareil verrouillé) pour éviter un rejeu tardif au mauvais moment. Les autres profils en `NotNow` (restrictions de base, icône) restent en file jusqu'au déverrouillage (corrigé le 2026-12-05 : avant, ils étaient retirés aussi) |
| `make-webclip.py <appareil>` | Génère `profiles/webclip-<appareil>.mobileconfig` (icône « Mon temps », `IsRemovable` false, plein écran, icône PNG générée) |

### Appareils

| Appareil | UDID | IP / MAC | Supervisé | Inscrit |
|---|---|---|---|---|
| iPad 5 Cyril (iOS 16.7.16, n° F9GTT2SHHLFC) | `c13bcaeb74adfff09b2bead35a27d64591aed05f` | .96 / `78:7b:8a:00:cc:94` (MAC matérielle, adresse privée désactivée) | ✅ | ✅ 2026-11-28 |
| iPhone Xs Tristan (iOS 18.7.12) | `00008020-0010784C2690003A` | .97 / `f0:99:b6:3e:48:00` (MAC matérielle, adresse privée désactivée) | ✅ | ✅ 2026-12-05 |
| iPhone 14 Pro Elias (iOS 27.2.1, n° CFCF4JY9PX, [[network/iphone-elias-identite\|fiche]]) | `00008120-0005444E36F3C01E` | .99 / `54:eb:e9:ba:c2:ea` (MAC matérielle, adresse privée désactivée ; ancienne privée `de:f0:14:39:bf:cd`) | ✅ | ✅ 2026-12-06 |

## Utilisation au quotidien (Home Assistant)

Depuis le 2026-12-12, tout le contrôle parental vit dans un **dashboard dédié « Contrôle parental »** (`/controle-parental`, entrée dans la barre latérale ; YAML : [scripts/home-assistant/dashboard-controle-parental.yaml](../../scripts/home-assistant/dashboard-controle-parental.yaml)). Sur l'Accueil ne reste que la tuile résumé « Contrôle parental » (appareils coupés, appareil verrouillé, session en cours, pause familiale), qui ouvre la page Aperçu. L'ancienne vue `/lovelace/controle-parental` du dashboard par défaut est supprimée. Les 8 pages ont `visible` limité à Rudy et Céline : les enfants, qui ont un compte HA, ne voient pas les pages (l'entrée reste dans leur barre latérale). C'est un masquage, pas un blocage ; à garder sur toute nouvelle page.

Pages (onglets), lisibles sur téléphone. Chaque enfant a une couleur d'accent fixe (Cyril violet, Tristan bleu, Elias sarcelle) ; l'orange signale les demandes et les pauses :

- **Aperçu** : cartes « 🙋 Demande de temps en attente » (seulement si un enfant attend), mode sessions et quota du jour, « Tout couper » / « Tout rétablir » (Internet, 6 appareils), une tuile par enfant (badge 🙋 demande ou 🔒 verrouillé ; appui = page de l'enfant), tuiles Apple TV, Switch 1 et Switch 2, et la pause familiale (lancer, prolonger, terminer). Un appui simple sur la notification de demande ouvre cette page.
- **Cyril / Tristan / Elias** : temps restant dans le titre, demande en attente (secours si la notification a disparu : « +15 min », « +30 min », « +1 h », « Refuser », ou une autre durée puis « Donner », via `script.temps_ecran_repondre_demande`), état (« 🔒 Verrouillé », « ▶ Session » ou « ⏸ Mode réduit », temps restant, Internet), « Session » / « Fin de session », « +15 », « +30 », « +60 » ; bloc « Joué ailleurs » (−15 / −30 / −60 / − autre) ; bloc « Appareil » : « Verrouiller » / « Débloquer » (mode Perdu immédiat), « Couper / Rétablir Internet ». Pas de minuteurs : les sessions les remplacent.
- **TV et Switch** : état Internet (« ⏱ jusqu'à HH:MM » si minuteur), minuteurs 30 min / 1 h / 2 h, « Couper / Rétablir Internet ».
- **Pauses** : pause familiale (15 min, 30 min, 45 min, 1 h ou durée réglable), appareils concernés, pauses automatiques (école matin / soir, athlétisme). Voir [Pause familiale](#pause-familiale-2026-12-05).
- **Semaine** : résumé hebdo du temps d'écran (la notification du dimanche ouvre cette page).
- **Réglages** : mode sessions, quotas par jour, arrêt sur inactivité (iPad de Cyril et iPhones, un seuil par appareil), durée de la puce « − autre ».

### Temps d'écran par sessions

- **Icône « Mon temps »** sur l'écran d'accueil de l'appareil : l'enfant voit son temps restant et lance / arrête lui-même sa session (quotas appliqués : sans temps restant le bouton est grisé). Fonctionne aussi en mode réduit : une icône web passe par Safari, donc le mode réduit autorise `com.apple.webapp` et `com.apple.mobilesafari`, avec un filtre web (`com.apple.webcontent-filter`, `WhitelistedBookmarks`) qui n'ouvre que `http://192.168.10.34:8082/`. Sans Safari autorisé, iOS masque l'icône (constaté le 2026-11-28). Testé : Arrêter puis Commencer depuis l'icône, y compris en mode réduit. Dans HA, le tableau de bord « Mon temps d'écran » (`/temps-cyril`) offre la même chose.
- Mode sessions **ON** : hors session, l'appareil est en **mode réduit** : seules les apps choisies pour l'enfant restent visibles (page « Apps du mode réduit » ; au départ Réglages, Horloge, Appareil photo, Photos, Messages, FaceTime, Musique, Météo, Localiser, Téléphone et Home Assistant). Un adulte lance la session depuis HA.
- Session : le mode réduit (et un éventuel mode Perdu) est retiré, +1 min utilisée par minute. À 5 min : bandeau orange « Plus que 5 minutes » sur la page « Mon temps » et notification aux parents (l'app HA n'est pas installée sur l'iPad : la notification `notify.mobile_app_ipad_gen_5` ne sert que si elle l'est un jour). À 0 : retour en mode réduit et notification à Rudy. Le mode Perdu (écran bloqué) reste manuel (« Verrouiller »).
- **Demander plus de temps** (depuis l'icône, quand le mode sessions est actif) : bouton « 🙋 Demander du temps » sous le bouton principal ; l'enfant ne choisit pas la durée. Rudy reçoit une notification avec « +30 min », « +1 heure », « +15 min », « Autre durée… » (minutes tapées dans la notification, 1 à 480) et « Refuser ». Le temps choisi est ajouté (comme les boutons +15/+30/+60 de HA) et la page affiche « ✅ Demande acceptée : +N min » ; refuser affiche « ❌ Demande refusée ». ⚠️ Sur iPhone, les boutons n'apparaissent qu'en **appui long** sur la notification (ou balayage à gauche → Options) ; un appui simple ouvre la page Aperçu du dashboard `/controle-parental` de HA, où la carte « Demande en attente » (visible si `input_text.temps_ecran_<appareil>_demande` n'est pas vide) offre les mêmes choix via `script.temps_ecran_repondre_demande`. Garde-fous (dans `portail.py`) : bouton actif seulement s'il reste **moins de 30 min** (grisé au-delà, avec « Possible quand il reste moins de 30 min. » ; choix de Rudy, 2026-12-06), une seule demande en attente, 30 s de pause après un refus, expiration sans réponse après 30 min. Pas de limite du nombre de demandes (choix de Rudy). L'enfant peut annuler sa demande en attente (« Annuler ma demande ») : la notification est retirée du téléphone de Rudy et le bouton « Demander du temps » revient (après 3 s). Automation `temps_ecran_portail_demande` : [scripts/home-assistant/temps-ecran-demande.yaml](../../scripts/home-assistant/temps-ecran-demande.yaml).
- **Appuis multiples** (2026-12-06) : sur la page « Mon temps », tous les boutons sont grisés dès le premier appui. Côté portail, un verrou par appareil ignore les appuis simultanés ; après Commencer/Arrêter, le bouton affiche « Un instant… » (grisé, page rafraîchie toutes les 3 s) jusqu'à ce que HA pousse le nouvel état (15 s maximum) ; Demander/Annuler sont ignorés 3 s après le dernier appui (un double appui sur « Demander » ne tombe pas sur « Annuler », qui apparaît au même endroit). Côté HA (2026-12-07, choix de Rudy : verrou par appareil), `script.temps_ecran_basculer` reste en `mode: queued` (il sert aux deux appareils : un mode `single` ignorerait l'appui d'un enfant juste après celui de l'autre) et commence par un anti-rebond : si `input_boolean.temps_ecran_<appareil>_session` a changé il y a moins de 3 s, la bascule est ignorée (`stop`). L'automation `temps_ecran_portail_basculer` appelle ce script, elle est donc couverte. Limites : si le MDM répond en plus de 2-3 s, la fenêtre peut être passée (le verrou du portail, 15 s, couvre encore ce cas) ; un appui moins de 3 s après un arrêt automatique est aussi ignoré. Sauvegardes : `hass/backups/verrou-bascule-20261206/` sur le Mac mini (`script.temps_ecran_basculer.avant-ecriture-20261207.json` = version juste avant l'ajout, avec Elias).
- Session demandée sans temps restant : refusée, notification « ⏳ Plus de temps » → ajouter du temps puis relancer.
- Quotas communs : lundi 1 h 30, mardi 0, mercredi 2 h 30, jeudi 1 h 30, vendredi 0, **week-end 4 h partagées** samedi + dimanche.
- Temps ajouté (+15/+30/+60) : valable le jour même (le week-end entier le samedi/dimanche).
- Remise à zéro (utilisé + ajouté) chaque nuit à 00:00, sauf dans la nuit de samedi à dimanche.

### Arrêt des sessions sur inactivité (2026-11-29, iPhones le 2026-12-16)

**iPad de Cyril (.96), iPhone de Tristan (.97) et iPhone d'Elias (.99)**, sur le Wi-Fi de la maison seulement. YAML : `scripts/home-assistant/temps-ecran-inactivite.yaml` (automation), `mdm.yaml` (capteurs rest et compteurs).

Une session lancée puis oubliée (iPad posé, écran éteint) consommait tout le quota. Automation `temps_ecran_garde_fous`, chaque minute (à :30) pendant une session, mode sessions actif :

- HA lit le trafic de l'iPad dans pfSense (`sensor.ipad_cyril_trafic_pf` = somme des `bytes_total` des états pf dont l'iPad est la source, rest sensor avec le compte `ha-appletv`, forcé à jour chaque minute). Si l'augmentation reste sous le **seuil (20 Ko/min)** pendant **10 min** consécutives : arrêt comme le bouton Arrêter (mode réduit, temps restant conservé) + notification à Rudy « Session de Cyril arrêtée (inactivité) ».
- **Réglages** (vue Réglages du dashboard Contrôle parental, section « Arrêt sur inactivité », 0 = jamais) : délai commun `input_number.temps_ecran_inactivite_min` (10) ; seuils par appareil `input_number.temps_ecran_seuil_activite_ko` (iPad, 20), `_ko_tristan` et `_ko_elias` (60). Compteurs par appareil : `input_number.temps_ecran_<appareil>_{session_min,inactif_min,trafic_prec,pics}` (+ `sans_signe_min` pour les iPhones), remis à zéro au début de chaque session.
- **iPhones (2026-12-16)** : capteurs `sensor.iphone_{tristan,elias}_trafic_pf` et `sensor.iphone_{tristan,elias}_nouveaux_etats_pf` (connexions ouvertes depuis moins de 2 min). Deux règles en plus de celles de l'iPad :
  - un **pic isolé** ne remet pas le compteur d'inactivité à zéro : il faut 2 minutes actives d'affilée, ou une minute « forte » (4 × le seuil, ou 10 nouvelles connexions). Ce second signal existe parce qu'en pleine utilisation la somme des octets baisse quand des connexions se ferment : une minute de jeu peut sembler calme (vu sur l'iPhone d'Elias le 16/12, 11:46 UTC) ;
  - l'inactivité n'est comptée que si l'iPhone a donné un **signe de vie sur le Wi-Fi** (trafic ou nouvelle connexion) dans les 5 dernières minutes. Parti du Wi-Fi (4G/5G, hors maison), il ne laisse dans pfSense que des états figés gardés ~24 h : le compteur est remis à 0, pas d'arrêt. Au repos sur le Wi-Fi, les iPhones donnent un signe de vie toutes les 1 à 3 min.
- **Mesure au repos du 16/12** (matin, 10 min, appareils en mode réduit, enfants absents ; Ko/min calculés comme l'automation) : iPad 0 à 1,2 ; iPhone de Tristan un pic à 41 (le reste ≤ 1,8) ; iPhone d'Elias pics à 28 et 48,5 (le reste ≤ 1,1). Bruit de fond : connexion APNs permanente (`17.188.185.x:5223`), échanges courts avec iCloud (`17.248.236.20:443`), Apple (`17.253.53.155:443`), un CDN Fastly (`151.101.129.64:443`, TCP et QUIC), AWS (`13.50.180.192:443`), DNS pfSense, mDNS. D'où 60 Ko/min pour les iPhones.
- **Page « Mon temps »** : ligne discrète « La session s'arrête après 10 min sans activité. » (valeur poussée par HA dans `rest_command.portail_etat`).
- **Pas de durée max par session** : un plafond d'1 h a été essayé puis retiré le même jour à la demande de Rudy (coupure sèche d'une partie en cours, inutile avec le quota).
- **Mesure du seuil (29/11, iPad verrouillé, mode réduit)** : 1 seul état pf (APNs, `17.x:5223`), variation du total de −9,6 Ko à +0,5 Ko par minute (les baisses = états qui se ferment, comptées 0). Au déverrouillage par une session : ~+82 Ko la première minute. Seuil retenu : 20 Ko/min, soit 40× le bruit de fond au repos ; toute navigation, vidéo ou jeu en ligne le dépasse largement. Mesure en usage réel à faire quand Cyril utilise l'iPad (graphe de `sensor.ipad_cyril_trafic_pf`), pour ajuster si besoin.
- **Limites** : un jeu ou une app **hors ligne** ne génère pas de trafic → session arrêtée après 10 min (relancer la session, ou monter le délai). Une vidéo en pause aussi. L'iPad en 4G n'est pas vu par pfSense (sans objet pour l'iPad Wi-Fi) ; un iPhone hors du Wi-Fi n'est jamais arrêté pour inactivité (son quota continue de baisser). Si pfSense ne répond pas, la minute n'est pas comptée (avant le 16/12, elle remettait le compteur à zéro).
- **Coupure = fermeture du jeu** : à l'arrêt d'une session (inactivité ou quota à 0), le mode réduit retire l'app et iOS la ferme ; la partie non sauvegardée est perdue. L'avertissement « Plus que 5 minutes ! » arrive en notification sur l'iPad (app HA connectée avec le compte de Cyril, voir ci-dessous), en plus de la page « Mon temps » et de l'iPhone de Rudy.
- **Test (29/11, délai réduit à 2 min puis restauré)** : arrêt après 3 min (1re minute active : trafic du déverrouillage), retour en mode réduit, notification envoyée.

### Pause familiale (2026-12-05)

Couper d'un coup tous les appareils des enfants pendant une durée choisie (repas, sortie…), puis tout remettre comme avant. **Pas encore appliqué dans HA** (helpers dans `configuration.yaml`, scripts, automations, carte). YAML : [scripts/home-assistant/pause-familiale.yaml](../../scripts/home-assistant/pause-familiale.yaml).

- **Au début** (`script.pause_familiale`, champ `duree` en minutes, ou la valeur de `input_number.pause_familiale_duree`) :
  - iPad de Cyril, iPhones de Tristan et d'Elias : la session en cours est arrêtée (le décompte s'arrête, le temps restant est gardé) et l'appareil passe en **mode réduit** (Téléphone, Messages, FaceTime, Photos, Musique… restent utilisables). **Plus de mode Perdu depuis le 2026-12-14** (choix de Rudy, après l'[incident de l'iPhone de Tristan](#dépannage-et-pièges)). Un appareil verrouillé à la main avant la pause (« Verrouiller », mode Perdu) le reste.
  - Appareils sans MDM (Switch 1, Switch 2, Apple TV) : **Internet coupé** (pfSense). Un minuteur Internet en cours est suspendu et relancé à la fin avec le temps qu'il lui restait.
  - **Liste à cocher** (sous les puces de la carte « Pause familiale », `input_boolean.pause_familiale_inclure_<appareil>`) : iPad de Cyril, iPhone de Tristan, iPhone d'Elias, Switch 1, Switch 2, Apple TV. **Cochés par défaut : iPad de Cyril et iPhones des 3 enfants** ; Switch 1, Switch 2 et Apple TV décochés. Le choix est mémorisé (après création des helpers, passer les trois premiers à « on » une fois : pas de `initial:`, qui serait réappliqué à chaque redémarrage de HA). Rien de coché : la pause ne fait rien et prévient les parents. Modifier la liste pendant une pause n'a pas d'effet sur elle : la fin rétablit ce qui avait été changé au début.
  - L'iPhone d'Elias est passé de `internet_tous` à `mdm_tous` le 2026-12-06 (comme Tristan).
  - Les parents reçoivent « ⏸ Pause familiale jusqu'à HH:MM » (`script.notifier_parents`).
- **Pendant** : « +15 » prolonge (`prolonger: 15`), relancer une durée remplace l'heure de fin. Une session lancée pendant la pause (icône « Mon temps » ou HA) est aussitôt arrêtée, retour au mode réduit (automation `pause_familiale_garde`). Pour libérer un seul enfant : décocher son appareil dans la liste, puis lancer sa session. Mode sessions désactivé : `temps_ecran_portail_etat` pousse quand même `actif = on` pour les appareils cochés, sinon `reconcilier.py` retirerait le mode réduit en pleine pause.
- **Délai possible** : un appareil verrouillé au début de la pause refuse le profil (`NotNow`) ; `reconcilier.py` réessaie toutes les 5 min, donc les apps peuvent rester visibles jusqu'à ~5 min après le déverrouillage.
- **À la fin** (heure atteinte : automation `pause_familiale_minuteur`, ou « Terminer » : `script.pause_familiale_fin`) : seul ce que la pause a changé est rétabli (état gardé dans `input_text.pause_familiale_etat`). Un appareil déjà verrouillé ou déjà coupé avant la pause le reste. Le mode réduit reste si le mode sessions est actif (état normal hors session) ; sinon il est retiré.
- **Les sessions ne redémarrent pas toutes seules** : le repas peut déborder, et le quota fondrait. L'enfant relance la sienne depuis « Mon temps », son temps restant est intact ; la notification de fin aux parents l'indique.
- **Redémarrage de HA** pendant une pause : les entrées gardent leur état, et l'automation de fin vérifie au démarrage et toutes les 5 min.
- **Limite** : hors du Wi-Fi de la maison (iPhone en 4G), le mode réduit n'arrive qu'au retour sur le Wi-Fi (voir Architecture).

- **Motif** (2026-12-12) : champ `motif` de `script.pause_familiale` (texte des notifications aux parents et du dashboard, gardé dans `input_text.pause_familiale_motif` pendant la pause ; absent = « Pause familiale 🍽️ »). Utilisé par les [pauses automatiques](#pauses-automatiques-2026-12-12).

**Depuis le téléphone des parents** :

- App Home Assistant (iPhone de Rudy, Samsung de Céline) : vue Contrôle parental, carte « Pause familiale » en tête. La tuile « Contrôle parental » de l'Accueil affiche « ⏸ Pause familiale jusqu'à HH:MM ».
- iPhone, en un geste : app **Raccourcis** → nouveau raccourci → action Home Assistant « Exécuter une action » (*Perform Action*) → `script.pause_familiale`, données `{"duree": 30}` ; le nommer « Pause familiale » pour le lancer par Siri, depuis l'écran d'accueil ou un widget. Même chose avec `script.pause_familiale_fin` pour « Fin de la pause ».
- Android (Céline) : widget Home Assistant « Action » sur l'écran d'accueil → `script.pause_familiale`, données `{"duree": 30}`.

### Pauses automatiques (2026-12-12)

Pause familiale lancée toute seule à heure fixe, demandée par Rudy. YAML : [scripts/home-assistant/pauses-automatiques.yaml](../../scripts/home-assistant/pauses-automatiques.yaml). **Appliqué dans HA le 2026-12-12** (sauvegardes : `/config/configuration.yaml.bak-pauses-auto-20261212`, Mac mini `hass/backups/pauses-auto-20261212/`). Test réel du 12/12 (pause manuelle 5 min avec motif) : verrouillage des 3 appareils et garde OK ; écourté à la demande de Rudy, fin automatique non revérifiée.

| Pause | Jours | Début | Fin | Motif affiché |
|---|---|---|---|---|
| École, matin (`ecole_matin`) | Jours d'école sauf le lundi (2026-12-13) | 08:00 | +15 min | « Départ à l'école 🎒 » |
| École, lundi tôt (`ecole_lundi`, 2026-12-13) | Lundis d'école (remplace 08:00 ce jour-là) | 07:30 | +15 min | « Départ à l'école 🎒 » |
| École, soir (`ecole_soir`) | Jours d'école (le vendredi soir aussi, jusqu'au samedi matin) | 19:00 | lendemain 07:00 | « Bonne nuit 🌙 » |
| Athlétisme (`athletisme`) | Samedi (vacances comprises) | 09:20 | +15 min | « Départ à l'athlétisme 🏃 » |

- **Même mécanisme que la pause familiale** : appareils cochés dans la liste de la carte, mode réduit / Internet coupé, état rétabli à la fin, garde contre les sessions lancées pendant la pause, « +15 » et « Terminer » disponibles.
- **Temps d'écran** : une session en cours est arrêtée au début (le décompte s'arrête, le temps restant est gardé), rien n'est décompté pendant la pause, et la session ne redémarre pas toute seule à la fin.
- **Suspendre** : interrupteur `input_boolean.pause_auto_<id>` (en bas de la carte « Pause familiale ») ; coupé = la pause ne se lance plus jusqu'à ce qu'on le rallume. Heures (`input_datetime.pause_auto_<id>_heure`), durées (`input_number.pause_auto_<id>_duree`) et fin du soir (`input_datetime.pause_auto_ecole_soir_fin`) réglables au même endroit.
- **Rappels aux enfants** (2026-12-14, automation `pauses_automatiques_rappel`) : notification « ⏸ Pause dans 10 min » puis « dans 5 min » (motif, heure de début et de fin, « sauvegarde ta partie »), seulement pour les pauses programmées actives ce jour-là, aux appareils cochés dans la liste, et pas si une pause est déjà en cours. Canal : app HA de l'appareil (table `cibles`) ; iPad de Cyril (`notify.mobile_app_ipad_de_cyril`) et, depuis le 2026-12-14, iPhones d'Elias (`notify.mobile_app_iphone_elias`) et de Tristan (`notify.mobile_app_iphone_tristan`), aussi dans `cible` de `temps_ecran_decompte`.
- **Pause déjà en cours** à l'heure prévue : la pause automatique est sautée (elle ne raccourcit pas une pause lancée à la main). Sauf le soir (choix de Rudy, 2026-12-12) : une pause en cours à 19:00 (souper qui déborde) est prolongée jusqu'à 07:00 le lendemain et prend le motif « Bonne nuit 🌙 ».
- **Jours d'école** : `binary_sensor.jour_d_ecole` (template) = lun–ven hors congés de la Fédération Wallonie-Bruxelles 2026-2027 (Toussaint 19–30/10, 2/11, 11/11, hiver 21/12–1/1, détente 22/2–5/3, lundi de Pâques 29/3, printemps 26/4–7/5, Pentecôte 17/5, été 3/7–29/8/2027). **À compléter chaque été** (attribut `calendrier_jusqu_au`) ; après cette date, tous les lun–ven comptent. Jour sans école imprévu : couper l'interrupteur ce jour-là.
- **Premier soir (2026-12-14)** : pause encore en mode Perdu, iPhone de Tristan bloqué (voir [Dépannage](#dépannage-et-pièges)) ; mode réduit depuis. L'app Horloge reste visible en mode réduit.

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
| `switch.verrouillage_ipad_cyril`, `switch.verrouillage_iphone_tristan` | Interrupteurs du mode Perdu |
| `script.mdm_mode_reduit` (appareil, actif) | Installe / retire le profil mode réduit via `rest_command.portail_reduit` (le portail envoie la liste actuelle de l'enfant ; plus de base64 dans HA depuis le 2026-12-16), met à jour `input_boolean.mdm_<appareil>_reduit` |
| `script.temps_ecran_session` (appareil, demarrer), `script.temps_ecran_basculer`, `script.temps_ecran_ajouter` (appareil, minutes) | Sessions et temps ajouté |
| `script.temps_ecran_retirer` (appareil, minutes, autre, raison), `input_number.temps_ecran_retirer_autre` | Temps joué ailleurs retiré du solde, puces « Joué ailleurs » des cartes appareils ([temps-ecran-retirer.yaml](../../scripts/home-assistant/temps-ecran-retirer.yaml)) |
| `script.temps_ecran_ajouter_autre` (appareil, minutes facultatif), `input_number.temps_ecran_ajouter_autre` | Durée libre ajoutée hors demande, carte appareil des vues enfants ([temps-ecran-ajouter-libre.yaml](../../scripts/home-assistant/temps-ecran-ajouter-libre.yaml)) |
| `sensor.temps_d_ecran_semaine` (attribut `donnees`), `script.temps_ecran_stats_envoyer` (tester), automation `temps_ecran_stats_hebdo` | Statistiques de la semaine et résumé du dimanche 20:00 aux parents ([temps-ecran-stats.yaml](../../scripts/home-assistant/temps-ecran-stats.yaml)) |
| `input_boolean.temps_ecran_actif`, `input_boolean.temps_ecran_<appareil>_session` | Mode sessions, session en cours |
| `input_number.temps_ecran_quota_{lundi…vendredi,weekend}`, `input_number.temps_ecran_<appareil>_{utilise,bonus}` | Quotas et compteurs (minutes) |
| `sensor.temps_d_ecran_quota_du_jour`, `sensor.<appareil>_temps_restant` | Calculés |
| Automations `temps_ecran_decompte`, `temps_ecran_minuit`, `temps_ecran_activation` | Décompte chaque minute, remise à zéro, activation |
| Automation `temps_ecran_garde_fous`, `sensor.<appareil>_trafic_pf`, `sensor.iphone_*_nouveaux_etats_pf` | Arrêt sur inactivité réseau |
| Automations `temps_ecran_portail_basculer` (webhook du portail, LAN) et `temps_ecran_portail_etat` (pousse restant/session/actif via `rest_command.portail_etat` à chaque changement, au démarrage, toutes les 5 min ; `inactivite` = délai d'arrêt sur inactivité, le même pour les 3 appareils depuis le 2026-12-16) | Icône « Mon temps » |
| Automation `temps_ecran_portail_demande` (webhook du portail, LAN) + `rest_command.portail_reponse` | Demande de temps → notification actionnable → temps ajouté, réponse affichée sur la page |
| `script.pause_familiale` (duree, prolonger), `script.pause_familiale_fin` (raison), automations `pause_familiale_minuteur` et `pause_familiale_garde`, `input_boolean.pause_familiale`, `input_datetime.pause_familiale_fin`, `input_text.pause_familiale_etat`, `input_number.pause_familiale_duree` | Pause familiale ([pause-familiale.yaml](../../scripts/home-assistant/pause-familiale.yaml)) ; `input_text.pause_familiale_motif` (2026-12-12) |
| Automation `pauses_automatiques`, `binary_sensor.jour_d_ecole`, `input_boolean.pause_auto_<id>`, `input_datetime.pause_auto_<id>_heure`, `input_number.pause_auto_<id>_duree`, `input_datetime.pause_auto_ecole_soir_fin` | Pauses automatiques ([pauses-automatiques.yaml](../../scripts/home-assistant/pauses-automatiques.yaml)) |
| Automation `mdm_evenements` (webhook, LAN, POST) | `mdm.CheckOut` → notification + coupure Internet ; commande HA refusée → notification |

YAML (rest_command, input_boolean, input_number, template) : [scripts/home-assistant/mdm.yaml](../../scripts/home-assistant/mdm.yaml), dans `/config/configuration.yaml`. Scripts, automations et dashboard sont créés via l'API (pas dans le dépôt, décrits ici).

### iPhone Xs de Tristan (2026-12-05)

Variante iPhone du modèle de l'iPad (choix de Rudy) : sessions HA, mode réduit entre les sessions, icône « Mon temps », demande de temps, mode Perdu.

- **Différences avec l'iPad** :
  - Contacts et Plans restent visibles (`visibles` de `iphone_tristan` dans `make-restrictions.py` : 25 apps masquées au lieu de 27).
  - Le mode réduit est le même profil que celui de l'iPad : Téléphone et Messages y sont déjà (avec Réglages, Horloge, Appareil photo, Photos, FaceTime, Musique, Météo, Localiser et l'icône Mon temps). Contacts n'y est pas, mais l'app Téléphone garde son onglet Contacts. Les appels d'urgence restent possibles dans tous les cas (règle iOS).
  - Effacement interdit et installation de profils interdite : mêmes protections que l'iPad (`allowEraseContentAndSettings`, `allowUIConfigurationProfileInstallation` à false). Les profils installés par le MDM ne sont pas supprimables. Seul le profil d'inscription MDM l'est (sans Apple Business Manager) : son retrait déclenche l'alerte et la coupure Internet de .97.
  - **Arrêt sur inactivité depuis le 2026-12-16** (avant : aucun, à cause des états figés en 4G). Le « signe de vie sur le Wi-Fi » (voir [Arrêt des sessions sur inactivité](#arrêt-des-sessions-sur-inactivité-2026-11-29-iphones-le-2026-12-16)) remplace la condition SSID. La page « Mon temps » affiche la règle des 10 min.
  - **App HA** sur l'iPhone depuis le 2026-12-14 (comptes `ttixhon` / `etixhon`) : l'avertissement « Plus que 5 minutes » et les rappels de pause y arrivent en notification, en plus de la page « Mon temps ». Les parents sont notifiés par `script.notifier_parents`.
- **Le MDM ne fonctionne que sur le Wi-Fi de la maison** (voir Architecture). Sans objet aujourd'hui : les iPhones des enfants n'ont pas de carte SIM et ne quittent pas la maison (Rudy, 2026-12-05). Le reste de ce point ne vaut que si l'un d'eux a un jour une SIM. En 4G, l'iPhone reçoit le push APNs mais ne peut pas récupérer la commande, et ne l'exécute qu'au retour sur le Wi-Fi. Cela concerne le mode Perdu, le mode réduit en fin de session ou de quota, et la sortie du mode réduit au début d'une session. L'icône « Mon temps » est inaccessible en 4G, car le portail est sur le LAN. Une session lancée hors de la maison ne lève donc pas le mode réduit tant qu'il n'est pas rentré. Exposer le MDM et le portail hors LAN (tunnel Cloudflare, etc.) reste une décision à prendre.
- **Profils refusés `NotNow` quand l'iPhone est verrouillé** : NanoMDM 0.9 (filekv) garde la commande en file mais **ne la renvoie pas** au déverrouillage. Constaté le 2026-12-05 : les profils envoyés à 12:30 étaient toujours `NotNow` à 18:30. Seul le mode réduit est réessayé, par `reconcilier.py` toutes les 5 min. Il faut donc renvoyer `InstallProfile` quand l'appareil est déverrouillé, et vérifier `Acknowledged` puis `ProfileList`. Le mode Perdu, lui, s'applique même verrouillé.
- **Tests (2026-12-05, iPhone déverrouillé)** : restrictions de base, icône et mode réduit installés (`ProfileList`). Session lancée depuis HA : mode réduit retiré, +1 min décomptée. Session arrêtée : mode réduit remis. Page « Mon temps » : « 4 h 00 », sans la règle d'inactivité. Compteur remis à 0.
- **Contournement possible** : une restauration par ordinateur (mode de récupération) efface l'iPhone et sa supervision **sans** événement `CheckOut` : pas d'alerte HA. On le voit à l'absence de check-in dans `docker logs mdm-nanomdm`.
- Un profil `com.apple.configurator.usbrestrictedmode` (« USB Accessories while locked allowed ») a été ajouté par Configurator à la supervision. Il est non géré et sans effet sur le contrôle parental.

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

### Apps du mode réduit (page parents, 2026-12-16)

Pour que Rudy **ou Céline** choisissent sans toucher au code quelles apps restent utilisables en mode réduit (hors session, temps épuisé, pauses), **par enfant**.

- **Accès** : dashboard HA « Contrôle parental » → Réglages → « Choisir les apps du mode réduit », ou directement `http://192.168.10.34:8082/parents` (Wi-Fi de la maison seulement). Le code parent (`PARENTS_PIN` du `.env`) est demandé une fois par téléphone, puis retenu un an (cookie).
- **Utilisation** : onglet de l'enfant, cocher / décocher, « Enregistrer ». Si l'enfant est en mode réduit à ce moment-là, la nouvelle liste lui est envoyée tout de suite (quelques secondes ; appareil verrouillé : `reconcilier.py` réessaie toutes les 5 min). Sinon elle sert au prochain passage en mode réduit.
- **Apps proposées** : apps Apple courantes (liste `APPLE` de `reduit.py`) et apps installées sur l'appareil (bouton « Actualiser la liste des apps installées », commande `InstalledApplicationList`). Une app Apple masquée par les restrictions de base reste invisible même cochée.
- **Toujours autorisées** (grisées) : icône « Mon temps » (`com.apple.webapp`), Safari limité au portail (sans eux iOS masque l'icône) et Home Assistant (rappels).
- **Sécurité** : page refusée depuis les IP des appareils des enfants (`ENFANTS_IPS`) en plus du code ; le lien du dashboard est dans une vue visible seulement des parents.
- **Fonctionnement** : `data/reduit-apps.json` → `reduit.py` génère `profiles/restrictions-reduit-<appareil>.mobileconfig` (même identifiant, `PayloadUUID` dérivé du contenu). HA ne garde plus de copie du profil : `script.mdm_mode_reduit` appelle `POST /reduit` du portail. `reconcilier.py` remplace une ancienne version restée sur l'appareil.

### Modifier les apps masquées

Éditer la liste `MASQUEES` (exceptions par appareil : `visibles` dans `APPAREILS`) dans `make-restrictions.py`, puis `python3 make-restrictions.py [appareil]` et renvoyer `InstallProfile` du fichier de l'appareil (même identifiant : le profil est remplacé). Le script régénère les fichiers demandés avec de nouveaux UUID : sans changement de contenu, inutile de les repousser. Bundle IDs des apps tierces : `InstalledApplicationList`. Les apps du **mode réduit** se choisissent sur la page parents (ci-dessus), plus dans le code.

Par appareil, dans `APPAREILS` : `masquees_en_plus` masque d'autres apps (tierces comprises) dans ses restrictions de base. iPhone d'Elias (2026-12-06, choix de Rudy) : Contacts et Plans visibles, SumUp Business masquée (pas désinstallée), Bitwarden et JBL One autorisées aussi en mode réduit (reprises dans la liste de départ de `reduit.py`) ; Chrome et Gmail non autorisés en mode réduit.

### Ajouter un appareil (iPhone d'Elias)

1. **Sauvegarde iCloud** de l'appareil, puis désactiver « Localiser ».
2. **Superviser** avec Apple Configurator (MacBook Pro, câble USB) : Préparer → Configuration manuelle → ☑ Superviser (☐ Apple School/Business, jumelage autorisé) → « Ne pas s'inscrire à un service de gestion » → écran de connexion Apple Business : champs vides, « Suivant » gris → organisation existante « Maison Tixhon » → Préparer (**efface l'appareil**).
3. Assistant de configuration, restauration iCloud (identifiant de l'enfant). Wi-Fi maison : **désactiver l'adresse Wi-Fi privée**.
4. **Inscription** : sur le LXC, `python3 make-enroll-profile.py`, puis `systemd-run --unit=mdm-profile-share --property=RuntimeMaxSec=3h /usr/bin/python3 /opt/mdm-pilote/serve-profile.py`. Télécharger `http://192.168.10.34:8081/enroll.mobileconfig` sur le Mac, le glisser sur l'appareil dans Configurator, valider dans Réglages → Profil téléchargé. Arrêter ensuite : `systemctl stop mdm-profile-share` (le fichier contient le secret SCEP).
5. Récupérer l'UDID dans les logs (`docker logs mdm-nanomdm | grep Authenticate`). Ajouter l'appareil dans `APPAREILS` de `make-restrictions.py`, `python3 make-restrictions.py <appareil>`, installer `profiles/restrictions-base-<appareil>.mobileconfig` (`InstallProfile`, vérifier `Acknowledged` ; `NotNow` = appareil verrouillé, la commande reste en file). Icône « Mon temps » : ajouter l'appareil dans `APPAREILS` de `portail.py` (prénom affiché), `python3 make-webclip.py <appareil>`, `InstallProfile` du webclip, `systemctl restart mdm-portail`. L'icône arrive en dernière page : la glisser une fois à la main dans le Dock (choix du 2026-11-28 : pas de disposition d'écran imposée par le MDM, pour laisser l'enfant ranger ses icônes ; Dock de l'iPad de Cyril : Mon temps, Musique, YouTube Kids).
6. **Réseau** : mettre la MAC matérielle dans la réservation DHCP pfSense, ajouter l'IP dans l'alias `ENFANTS_MDM` (+ apply). Si Kea garde l'ancienne IP : voir dépannage.
7. **HA** (modèle : Tristan, 2026-12-05) : ajouter l'appareil dans les tables `appareils` de `script.mdm_mode_perdu` (avec `objet`, ex. « l'iPhone », pour le message), `script.temps_ecran_session` et de l'automation `mdm_evenements`, `udids` de `script.mdm_mode_reduit`, dans `APPAREILS` des automations `temps_ecran_*` (dont `temps_ecran_portail_*` et la table `appareils` de `temps_ecran_portail_demande`, avec les entités déclencheuses de `temps_ecran_portail_etat`), dans les sélecteurs des scripts ; créer `input_boolean.mdm_<app>_verrouille`, `input_boolean.temps_ecran_<app>_session`, `input_number.temps_ecran_<app>_{utilise,bonus}`, le sensor `<app>_temps_restant`, un switch de verrouillage ; adapter sa carte dans la vue « Contrôle parental » (même modèle que la carte iPad Cyril, YAML dans le dépôt). Sans app HA sur l'appareil, ne rien mettre dans `cible` de `temps_ecran_decompte` (la notification « Plus que 5 minutes » à l'enfant est alors sautée). Pause familiale : le déplacer de `internet_tous` vers `mdm_tous` dans `script.pause_familiale` et `script.pause_familiale_fin` (avec son sensor de temps restant), et ajouter sa session aux déclencheurs de `pause_familiale_garde`. Arrêt sur inactivité : l'ajouter à `for_each` et aux tables (`seuil_entite`, `nom`) de `temps_ecran_garde_fous` et au déclencheur `debut`, créer son bloc rest (trafic + nouveaux états) et ses compteurs (voir `mdm.yaml`), plus un seuil `temps_ecran_seuil_activite_ko_<prénom>`.
8. **Ordre** : n'ajouter l'appareil dans `temps_ecran_portail_etat` et dans `UDIDS` de `reduit.py` (utilisé par `reconcilier.py` et le portail) qu'après avoir lancé `script.mdm_mode_reduit` (actif) pour lui ; sinon le reconcilier installe le mode réduit sans que HA le sache (`input_boolean.mdm_<app>_reduit` à off), et la première session ne le retire pas.

### Déployer la demande de temps (RtxTools #12)

1. HA : ajouter `rest_command.portail_reponse` (voir [mdm.yaml](../../scripts/home-assistant/mdm.yaml)), recharger les Commandes REST.
2. HA : créer l'automation de [temps-ecran-demande.yaml](../../scripts/home-assistant/temps-ecran-demande.yaml) avec un `webhook_id` aléatoire et les bons services dans la liste `parents`.
3. LXC 123 : copier `portail.py` dans `/opt/mdm-pilote`, ajouter `HA_WEBHOOK_DEMANDE=http://192.168.10.10:8123/api/webhook/<id>` au `.env`, `systemctl restart mdm-portail`.
4. Test : depuis l'icône, « Demander du temps » → notification → « +30 min » (puis une autre fois « Autre durée… ») → le temps restant augmente et la page affiche « Demande acceptée ».

### Notifier aussi Céline (Android Samsung, 2026-12-02)

La demande de temps part vers tous les téléphones de la liste `parents` de l'automation `temps_ecran_portail_demande` (`{service, os}`). Le premier parent qui répond l'emporte ; la notification est ensuite retirée chez l'autre (`clear_notification` avec le tag de la demande). Sur Android, la notification n'a que 3 boutons (**+30 min**, **Autre durée…** avec saisie des minutes, **Refuser**) ; un appui simple ouvre la vue Contrôle parental (carte « Demande en attente », avec +15 / +1 h).

1. Samsung A54 de Céline : l'app **Home Assistant** est déjà connectée (appareil `SM-A546B`, `device_tracker.sm_a546b`, rattaché à `person.celine`), service `notify.mobile_app_sm_a546b`. Conseillé : batterie de l'app sur « Non restreinte » (Paramètres → Applications → Home Assistant → Batterie), sinon Samsung peut retarder les notifications.
2. Vérifier le service dans Outils de développement → Actions (« mobile_app ») : il suit le nom de l'appareil à l'inscription de l'app, pas le nom affiché dans HA.
3. L'automation contient ce service (`os: android`) ; appliquée dans HA le 2026-12-02 (webhook conservé).
4. Test : « Demander du temps » sur l'iPad → notification sur les deux téléphones → répondre sur l'un, elle disparaît sur l'autre.

**Toutes les autres notifications parents** (plus que 5 min, fin de session, temps écoulé, échecs pfSense, mode Perdu / réduit, événements MDM…) passent par `script.notifier_parents` ([notifier-parents.yaml](../../scripts/home-assistant/notifier-parents.yaml)), appliqué dans HA le 2026-12-02 (liste des automations et scripts concernés en tête du fichier). Sauvegarde des configs d'origine : `~/Documents/ha-backup-notif-celine-20261202/` sur le Mac mini. Les automations maison (fumée, gel, électricité…) notifient toujours Rudy seul. Ne pas toucher aux notifications vers l'iPad de Cyril.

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
- **iPhone bloqué en mode Perdu, sans réseau (incident du 2026-12-14)** : l'iPhone de Tristan, verrouillé à 19:00 par la pause, a répondu au MDM jusqu'à 19:49 puis a perdu le Wi-Fi (cause inconnue). `DisableLostMode` (19:53) est resté en file, alors que HA affichait « débloqué ». Sans réseau, aucun ordre n'arrive, et en mode Perdu on ne peut ni taper le code ni choisir un Wi-Fi. **Solution** : brancher l'iPhone en USB à un Mac sur le Wi-Fi de la maison, Réglages Système → Général → Partage → Partage Internet, de « Wi-Fi » vers « iPhone USB » ; la commande en file est exécutée dès que l'iPhone a du réseau. Vérifier avec `mdmcmd.py <UDID> '{"RequestType":"DeviceInformation","Queries":["IsMDMLostModeEnabled"]}'`. Ne pas redémarrer l'appareil. Le risque demeure avec les boutons « Verrouiller ».
- **Templates HA** : `range()` limité à 100 000 valeurs (bac à sable), et les données `perform-action` des puces Mushroom ne sont pas rendues comme templates (d'où `script.temps_ecran_basculer`).

## Historique

- 2026-11-28 : LXC 123, NanoMDM + SCEP, NPM, alias et règle APNs pfSense. Certificat push. Supervision et inscription de l'iPad de Cyril, tests mode Perdu (aussi Internet coupé). Intégration HA (mode Perdu, webhook, dashboard). Restrictions de base (27 apps Apple masquées, effacement et profils interdits). Temps d'écran par sessions (quota journalier, +temps, mode réduit hors session), activé par l'interrupteur général. Test quota → 0 → mode réduit réussi. Icône « Mon temps » (portail LAN) et tableau de bord HA « Mon temps d'écran ». ⚠️ L'app HA de l'iPad est connectée avec le compte admin de Rudy : créer un compte Cyril non admin (à faire par Rudy). Réservation DHCP .96 corrigée (nouvelle MAC) et bail Kea supprimé.
- 2026-11-28 : demande de temps depuis l'icône « Mon temps » (RtxTools #12) : code et doc, déploiement à faire.
- 2026-11-29 : arrêt des sessions après 10 min sans activité réseau (mesurée via pfSense), réglable dans HA, rappel sur la page « Mon temps ». Durée max 1 h essayée puis retirée.
- 2026-11-29 : incident mode réduit absent hors session (InstallProfile `NotNow` sur iPad verrouillé à la fin du test de l'arrêt sur inactivité), profil réinstallé, vérification périodique `reconcilier.py` (toutes les 5 min).
- 2026-12-02 : la demande de temps notifie aussi Céline (Android Samsung, 3 boutons), liste `parents` dans l'automation ; notification retirée chez l'autre parent après réponse. Service de Céline : `notify.mobile_app_sm_a546b`. `script.notifier_parents` pour toutes les autres notifications parents (appliqué dans HA).
- 2026-12-05 : iPhone Xs de Tristan (variante iPhone) : restrictions de base par appareil (Contacts et Plans visibles), icône « Mon temps », sessions et mode réduit HA, mode Perdu, carte dans « Contrôle parental », .97 dans `ENFANTS_MDM`. Pas d'arrêt sur inactivité pour lui (4G invisible pour pfSense). `reconcilier.py` ne retire plus de la file que les commandes du mode réduit.
- 2026-12-05 : pause familiale (tous les appareils des enfants coupés pour une durée, état rétabli à la fin), carte en tête de « Contrôle parental », raccourcis téléphone.
- 2026-12-06 : iPhone 14 Pro d'Elias supervisé et inscrit. Réservation DHCP .99 sur la MAC matérielle, .99 dans `ENFANTS_MDM`, baux Kea supprimés. Restrictions de base (Contacts et Plans visibles, SumUp Business masquée), icône « Mon temps », mode réduit propre à l'appareil (Bitwarden et JBL One en plus, `restrictions-reduit-iphone_elias.mobileconfig`, base64 dans `profils_b64` de `script.mdm_mode_reduit`). HA : helpers, sensor, switch de verrouillage, sessions, mode Perdu, demande de temps, carte dans « Contrôle parental », pause familiale (passé dans `mdm_tous`). Pas d'arrêt sur inactivité (`inactivite` = 0, comme Tristan). Test réel : mode réduit → session (retiré) → arrêt (réinstallé), tous `Acknowledged`. Ajouté à `UDIDS` de `reconcilier.py` ensuite. Sauvegardes : `/config/backup-elias-20261206/` (HA), `/root/backup-elias-20261206-1312/` (LXC 123).
- 2026-12-12 : pauses automatiques (jours d'école 08:00 15 min et 19:00 → lendemain 07:00, samedi 09:20 15 min), suspendables depuis la carte « Pause familiale » ; champ `motif` de `script.pause_familiale`.
- 2026-12-13 : pause automatique du lundi 07:30 (15 min, lundis d'école) ; celle de 08:00 n'a plus lieu le lundi (inutile, demande de Rudy).
- 2026-12-14 : rappels aux enfants 10 et 5 min avant les pauses automatiques (app HA ; iPad de Cyril seulement tant que les iPhones n'ont pas l'app).
- 2026-12-14 : pause familiale et pauses automatiques en mode réduit au lieu du mode Perdu, après le blocage de l'iPhone de Tristan (sauvegarde : Mac mini `hass/backups/pause-reduit-20261214/`).
- 2026-12-16 : apps du mode réduit choisies par enfant sur une page parents du portail (`/parents`, code parent), sans passer par le code ; `reduit.py`, `POST /reduit` appelé par `script.mdm_mode_reduit` (fin du base64 dans HA), `reconcilier.py` remplace une version périmée, bouton dans Réglages du dashboard.
- 2026-12-16 : arrêt sur inactivité étendu aux iPhones de Tristan et d'Elias (seuil 60 Ko/min chacun, tolérance aux pics isolés, pas de comptage hors du Wi-Fi), libellés de la section Réglages clarifiés (sauvegarde : Mac mini `hass/backups/inactivite-20261216/`).
