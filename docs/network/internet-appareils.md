# Coupure Internet par appareil (Apple TV, Switch 1 et 2, iPad, iPhones)

On coupe Internet appareil par appareil au niveau de pfSense, depuis des interrupteurs Home Assistant. tvOS n'a pas de contrôle du temps d'écran, d'où le besoin pour l'Apple TV. Mis en place le 2026-10-09 pour l'Apple TV, puis étendu le 2026-10-10 aux appareils des enfants.

Les appareils coupés gardent l'accès au LAN (AirPlay, HomeKit, médias locaux) : seul Internet est bloqué.

## Appareils

| Appareil | Utilisateur | IP (réservation DHCP) | MAC | Interrupteur HA |
|---|---|---|---|---|
| Apple TV 4K | salon | 192.168.10.93 | f0:b3:ec:25:6d:2e | `switch.internet_apple_tv` |
| Nintendo Switch (Switch 1) | | 192.168.10.92 | 5c:0c:e6:28:2c:18 (Wi-Fi, vérifiée le 2026-12-18) | `switch.internet_switch` |
| Nintendo Switch 2 (câble, dock) | | 192.168.10.91 (à réserver) | 4c:30:6a:ce:c9:f6 | `switch.internet_switch_2` |
| Nintendo Switch 2 (Wi-Fi) | | 192.168.10.89 (à réserver) | 4c:30:6a:bf:73:8e | `switch.internet_switch_2` |
| iPad 5th gen | Cyril | 192.168.10.96 | ae:33:8b:ad:c5:93 (privée, « Fixe ») | `switch.internet_ipad_cyril` |
| iPhone Xs | Tristan | 192.168.10.97 | f0:99:b6:3e:48:00 (matérielle, adresse privée désactivée) | `switch.internet_iphone_tristan` |
| iPhone 14 Pro | Elias | 192.168.10.99 | de:f0:14:39:bf:cd (privée, « Fixe ») | `switch.internet_iphone_elias` |

**Ajouter un appareil** : réservation DHCP dans pfSense, puis un helper template switch dans HA (même modèle que les autres, avec l'IP), puis une carte dans la vue « Contrôle parental » du dashboard. Aucun YAML à modifier.

### Limites

- **Adresse Wi-Fi privée (iOS)** : elle doit rester sur « Fixe » ou « Désactivée ». En « Rotative », la MAC change, donc l'IP aussi, et l'appareil échappe à la coupure. pfSense CE ne filtre pas par MAC (les règles Ethernet n'existent que dans pfSense Plus), et ça ne servirait à rien puisque c'est justement la MAC qui change. La seule vraie parade est « Deny unknown clients » sur le DHCP, trop contraignant sur un réseau partagé : à envisager avec un Wi-Fi/VLAN enfants séparé.
- **Données mobiles** : un iPhone avec de la data bascule en 4G/5G. Pour ça, il faut le Temps d'écran d'Apple.
- « Limiter le suivi de l'adresse IP » (iOS) n'a aucun impact : ce trafic passe aussi par pfSense.

## Chaîne de commande

```
Dashboard HA (Accueil) → switch.internet_<appareil>   (helpers template, créés dans l'UI)
  → script.internet_appareil (ip, bloquer)            ip = une IP ou plusieurs (« a,b,c » ou liste) ; mode queued
      1. rafraîchit sensor.appareils_internet_coupe et calcule la nouvelle liste d'IP
      2. rest_command.pfsense_alias_set     PATCH de l'alias INTERNET_BLOQUE (vérifie status 200)
      3. rest_command.pfsense_apply         recharge le filtre (vérifie status 200)
      4. au blocage seulement : pause 5 s → rest_command.pfsense_kill_states pour chaque IP, pause 10 s → kill à nouveau
      5. rafraîchit le capteur
  ← sensor.appareils_internet_coupe (rest, toutes les 60 s) : nombre d'appareils coupés, attributs `id` et `address`
  ← chaque switch : on = l'IP n'est PAS dans `address`
```

`script.appletv_internet` (champ `bloquer`) est un raccourci vers `script.internet_appareil` avec l'IP .93. Il est utilisé par le switch Apple TV et par le minuteur.

## Dashboard

- **Accueil → Actions rapides → « Apple TV »** : bascule Internet de l'Apple TV.
- **Accueil → tuile « Contrôle parental »** : résumé (vert/violet = Internet OK partout, rouge = au moins un appareil coupé). Toucher ouvre la vue.
- **Dashboard dédié `/controle-parental`** (depuis le 2026-12-12, remplace la vue `/lovelace/controle-parental` du 2026-11-28) : pages Aperçu (« Tout couper », « Tout rétablir », une tuile par appareil), une page par enfant, TV et Switch, Pauses, Semaine, Réglages (mode sessions, quotas). Puce « Couper / Rétablir Internet » (avec confirmation) ; minuteurs 30 min / 1 h / 2 h pour les appareils sans MDM (Apple TV, Switch). Les iPad et iPhones des enfants sont pilotés par sessions (voir [[network/mdm-local]]). YAML : [scripts/home-assistant/dashboard-controle-parental.yaml](../../scripts/home-assistant/dashboard-controle-parental.yaml).
- « Tout couper » / « Tout rétablir » appellent directement `script.internet_appareil` avec les 7 IP (Switch 2 ajoutée le 2026-12-18, avec ses 2 IP) : un seul PATCH + apply pour tous (~17 s pour couper, ~1 s pour rétablir). Les tuiles, elles, passent par les switches, un appareil à la fois.
- Pourquoi pas des appels en parallèle : le PATCH remplace toute la liste de l'alias. Deux scripts lancés en même temps liraient la même liste de départ et le second écraserait le premier. D'où le mode `queued` et le passage groupé pour « Tout ».

## Minuteurs des enfants

- `timer.temps_ecran_<appareil>` pour `iphone_elias`, `iphone_tristan`, `ipad_cyril`, `switch`, `switch_2` (`restore: true`).
- `script.minuteur_appareil` (champs `appareil`, `minutes`) : ouvre Internet si c'est coupé, puis lance le minuteur de l'appareil.
- Automation `enfants_temps_ecoule` : à la fin d'un minuteur, coupe l'appareil et notifie l'iPhone de Rudy, plus l'iPad de Cyril quand c'est lui.
- Automation `enfants_avertissement_5min` : « Plus que 5 minutes ! » sur les appareils qui ont l'app HA. Pour l'instant seul l'iPad de Cyril l'a (`notify.mobile_app_ipad_gen_5`). Pour les iPhones, il faudrait y installer l'app HA, puis ajouter un trigger et une cible dans l'automation.
- Automation `enfants_coupure_manuelle` : une coupure manuelle annule le minuteur de l'appareil.
- Testé le 2026-10-10 avec 1 min sur l'iPad de Cyril : coupure automatique à la fin (29 → 0 connexion).

## Minuteur (temps d'écran Apple TV)

Mêmes boutons que les autres appareils, dans la vue « Contrôle parental ». L'Apple TV garde ses propres automations, à cause des alertes sur la TV LG :

- `script.appletv_minuteur` (champ `minutes`) : ouvre Internet si c'est coupé, puis lance `timer.temps_ecran_apple_tv` (`restore: true`, survit à un redémarrage de HA). Relancer une durée remplace la précédente.
- Automation `appletv_avertissement_5min` : déclenchée au démarrage du minuteur, attend jusqu'à 5 min de la fin, puis affiche une alerte « Plus que 5 minutes ! » sur la TV LG. On utilise une attente plutôt qu'un trigger template `now()`, qui n'est réévalué qu'une fois par minute.
- Automation `appletv_temps_ecoule` : sur `timer.finished`, coupe Internet, affiche une alerte sur la TV et notifie l'iPhone de Rudy.
- Automation `appletv_coupure_manuelle` : une coupure manuelle annule le minuteur en cours.

- Automation `appletv_coupure_veille` (ajoutée le 2026-11-05) : 15 s après le passage de `switch.internet_apple_tv` de on à off (minuteur fini, « Couper » ou « Tout couper »), appelle `media_player.turn_off` sur `media_player.salon_2` pour mettre l'Apple TV en veille. L'intégration Apple TV passe par le LAN, donc elle marche Internet coupé. Les 15 s laissent le temps de voir l'alerte. Créée via l'API HA ; **pas encore testée** (à faire quand la TV est libre). Elle ne bloque pas la remise en marche à la télécommande, seulement Internet reste coupé.
- Automation `switch_coupure_tv` (2026-11-05) : même logique pour la Switch, 15 s après la coupure de `switch.internet_switch`, éteint la TV LG (`media_player.lg_webos_tv_oled65c11lb`). La Switch n'a pas d'API : elle ne s'éteint que par CEC (réglage « Synchroniser avec l'alimentation de la TV », en dock). **Pas encore testée.**

## Switch 2 (2026-12-18)

Une Nintendo Switch 2 rejoint la Switch 1. Elle est gérée exactement comme elle : appareil sans MDM, coupure Internet pfSense, minuteurs 30 min / 1 h / 2 h, case dans la pause familiale (décochée par défaut), incluse dans « Tout couper » / « Tout rétablir ». Dans HA, l'ancienne s'affiche désormais « Switch 1 » ; ses entités gardent leur nom (`switch.internet_switch`, `timer.temps_ecran_switch`).

Mise en place (le YAML du dépôt ne couvre que le dashboard et la pause familiale) :

La Switch 2 sert en câble (dock sur la TV) **et** en Wi-Fi (mode portable) : une MAC par interface, donc **deux IP** réservées, toujours coupées et rétablies ensemble (`script.internet_appareil` accepte « a,b »). La Switch 1 ne sert plus qu'en Wi-Fi : sa réservation `.92` est déjà sur sa MAC Wi-Fi (`5c:0c:e6:28:2c:18`, vérifiée sur la console le 2026-12-18), rien à changer.

1. **pfSense** : réservations DHCP `192.168.10.91` → `4c:30:6a:ce:c9:f6` (câble) et `192.168.10.89` → `4c:30:6a:bf:73:8e` (Wi-Fi). Supprimer les anciens baux (`.205`, `.216`). Rien à faire côté alias ni règle : `INTERNET_BLOQUE` est géré par HA.
2. **HA, helpers (UI)** :
   - template switch `switch.internet_switch_2` « Internet Switch 2 », copie de `switch.internet_switch` avec `ip: 192.168.10.91,192.168.10.89` ; état on seulement si **aucune** des deux IP n'est dans `address` ;
   - `timer.temps_ecran_switch_2` (`restore: true`) ;
   - `input_boolean.pause_familiale_inclure_switch_2` (bloc `input_boolean` de [pause-familiale.yaml](../../scripts/home-assistant/pause-familiale.yaml), laissé à off).
3. **HA, scripts et automations (UI)** : vérifier que `script.minuteur_appareil` accepte `appareil: switch_2` (si l'IP est tirée d'une table, y ajouter `switch_2: "192.168.10.91,192.168.10.89"`), et ajouter `timer.temps_ecran_switch_2` / `switch.internet_switch_2` aux déclencheurs de `enfants_temps_ecoule` et `enfants_coupure_manuelle`.
4. **Scripts `pause_familiale` et `pause_familiale_fin`** : recopier depuis [pause-familiale.yaml](../../scripts/home-assistant/pause-familiale.yaml) (entrée `switch_2` dans `internet_tous` / `internet`).
5. **Dashboard** : recharger [dashboard-controle-parental.yaml](../../scripts/home-assistant/dashboard-controle-parental.yaml) (tuile Aperçu, section « Switch 2 » de la page TV et Switch, case dans la pause, IP dans « Tout couper »).
6. **TV** : la Switch 2 est sur la TV LG C1 du salon (confirmé le 2026-12-18), comme la Switch 1 : ajouter `switch.internet_switch_2` comme déclencheur de `switch_coupure_tv` (coupure → TV éteinte 15 s plus tard), et activer la synchro d'alimentation HDMI-CEC sur la console.

**Mise en place faite le 2026-12-18** (sauvegarde avant changement : `hass/backups/switch2-20261218/`) :
- pfSense : réservations `.91` (câble) et `.89` (Wi-Fi) créées avec le compte API `claude`, puis apply DHCP. Les deux IP étaient libres : hors plage dynamique (`.200`–`.250`), aucune réservation, absentes de la table ARP, sans réponse au ping.
- Anciens baux **non supprimés** : il faut `rtixhon` via `diagnostics/command_prompt` (le compte `claude` a 403 sur les baux), pas fait sans l'accord de Rudy. Tant que la console n'a pas renouvelé son bail (dock débranché puis rebranché, console redémarrée ou Wi-Fi coupé puis rallumé), elle garde `.205` (câble) / `.216` (Wi-Fi), et couper la Switch 2 n'a aucun effet réel.
- HA : `switch.internet_switch_2` (helper template, config entry « Internet Switch 2 »), `timer.temps_ecran_switch_2`, `input_boolean.pause_familiale_inclure_switch_2` (dans `/config/configuration.yaml`, à off). Option « Switch 2 » ajoutée au sélecteur de `script.minuteur_appareil` : il construit `switch.internet_<appareil>` / `timer.temps_ecran_<appareil>`, il n'y a pas de table d'IP.
- Switch 1 renommée sans toucher aux entity_id : nom d'entité « Internet Switch 1 » (le préfixe « Internet » est retiré dans la notification de `enfants_temps_ecoule`), timer « Temps écran Switch 1 », case « Pause : Switch 1 ». Automation `switch_coupure_tv` renommée « Switch 1 / 2 : Internet coupé → extinction TV LG ».
- Test : couper puis rétablir `switch.internet_switch_2` → `.91` et `.89` entrent puis sortent de `INTERNET_BLOQUE` (alias vide avant et après).
- Restent : synchro d'alimentation HDMI-CEC à activer sur la console ; carte de l'Accueil (fin du fichier dashboard, compteur d'appareils coupés) pas mise à jour.

Le temps joué sur la Switch 2 par un enfant se retire de son quota comme pour la Switch 1 : puces « Joué ailleurs » de sa page (voir `script.temps_ecran_retirer`).

**Messages sur la TV** : `notify.lg_webos_tv_oled65c11lb` (toast) et `system.notifications/createToast` ne s'affichent **pas** quand l'entrée HDMI de l'Apple TV est à l'écran. Seule une alerte passe, via `webostv.command`, commande `system.notifications/createAlert` avec un bouton OK. Elle reste à l'écran jusqu'à ce qu'on appuie sur OK (télécommande LG).

## pfSense

- **Règle** (LAN, juste après la règle APNs ci-dessous, avant `Default allow LAN`) : `block` IPv4, source alias `INTERNET_BLOQUE`, destination `!lan`, log activé, toujours active. Description : `Bloquer Internet appareils (alias INTERNET_BLOQUE, piloté par Home Assistant)`.
- **Règle APNs MDM** (ajoutée le 2026-11-28, juste **avant** la règle de blocage) : `pass` IPv4 TCP, source alias `ENFANTS_MDM`, destination `17.0.0.0/8` port 5223. Description : `APNs pour le MDM, même quand Internet est coupé`. Un appareil coupé reste joignable par le MDM local (voir [[network/mdm-local]]). Le serveur MDM lui-même est sur le LAN, donc jamais bloqué.
- **Alias** `ENFANTS_MDM` (host) : appareils inscrits au MDM local, pour l'instant l'iPad de Cyril (`192.168.10.96`). Géré à la main, pas par HA.
- **Alias** `INTERNET_BLOQUE` (host) : contient les IP actuellement coupées, géré uniquement par HA. Ne pas l'éditer à la main, sauf en cas de dépannage ; HA le relit toutes les 60 s.
- Pas d'IPv6 global sur le LAN : le blocage IPv4 suffit. Les iPhones ont des adresses IPv6 ULA (`fdf9:…`), non routables vers Internet. À revoir si l'IPv6 est activé un jour.
- **Compte API** `ha-appletv`, avec 9 privilèges seulement : `firewall-rules-get`, `firewall-rule-get`, `firewall-rule-patch`, `firewall-apply-post`, `firewall-states-get`, `firewall-states-delete`, `firewall-aliases-get`, `firewall-alias-get`, `firewall-alias-patch`. Le nom date de la première version, Apple TV seule.
- HA passe par `https://pfsense.tixhon.be` (NPM, certificat valide) : l'API n'est pas servie en HTTPS sur `192.168.10.1`.

Diagnostic : `GET /api/v2/diagnostics/table?id=INTERNET_BLOQUE` montre ce que pf a réellement chargé. Après un apply, la table doit correspondre à l'alias.

### Piège : `rest_command` sans `content_type` → 415

Sans `content_type`, un `rest_command` HA sans payload envoie `application/octet-stream`. L'API pfSense répond alors `415 CONTENT_HANDLER_CANNOT_DECODE_CONTENT` et ne recharge rien. HA ne remonte pas d'erreur si on ne lit pas la réponse. C'était la vraie cause des coupures et rétablissements sans effet du 2026-10-09. Correctif : `content_type: application/json` + `payload: "{}"` sur `pfsense_apply`. Le script vérifie les statuts.

### Piège : l'apply est asynchrone

`POST /firewall/apply` répond en ~100 ms (`applied: true`), mais pfSense recharge le filtre en arrière-plan. pf ne bloque que les **nouvelles** connexions : si on coupe les connexions avant que le filtre soit rechargé, l'appareil se reconnecte et ses nouvelles connexions survivent au blocage. D'où la pause de 5 s avant la coupure, puis le second passage 10 s plus tard.

Un stream en cours peut continuer 1 à 2 minutes sur le tampon de lecture même quand le blocage fonctionne. Pour vérifier, avancer dans le film.

### Piège : DNS de secours du superviseur HA

Le 2026-10-12, le minuteur de 30 min de l'iPhone de Tristan n'a rien coupé. Depuis 18:25, HA n'arrivait plus à résoudre `pfsense.tixhon.be` : le capteur `rest` était `unavailable`, et le script s'arrêtait sur la condition `alias_id is number`, sans aucune erreur visible.

Cause probable : le DNS interne du superviseur (CoreDNS) a basculé une fois sur son DNS de secours (Cloudflare, `fallback: true`). Cloudflare ne connaît pas ce nom interne, qui n'existe que dans la réécriture AdGuard. La réponse « nom inconnu » est alors restée en cache, côté CoreDNS et côté HA.

Correctifs :
- DNS de secours désactivé (`supervisor /dns/options {"fallback": false}`) : HA n'interroge plus qu'AdGuard (`192.168.10.12`).
- `script.internet_appareil` envoie une notification « ⚠️ Coupure Internet en échec » sur l'iPhone de Rudy quand pfSense est injoignable ou que le PATCH ou l'apply échoue, au lieu de s'arrêter en silence.

Dépannage : redémarrer le DNS du superviseur (`supervisor /dns/restart`), puis `rest.reload`.

## Home Assistant

- YAML (`rest_command` + sensor `rest`) : [scripts/home-assistant/internet-appareils.yaml](../../scripts/home-assistant/internet-appareils.yaml), en fin de `/config/configuration.yaml`. Secrets `pfsense_ha_user` / `pfsense_ha_password` dans `secrets.yaml`.
- Édition des fichiers : add-on « Advanced SSH & Web Terminal », `ssh rtixhon@192.168.10.10` (clé du Mac Mini), `sudo` pour écrire dans `/config`. Après modification : `POST /api/config/core/check_config`, puis recharger `rest_command` et `rest`.
- Scripts, switches, timer, automations et dashboard sont créés via l'API/UI (pas dans le YAML).

## Historique

- 2026-10-09 : règle Apple TV seule, activée ou désactivée par HA. Elle réutilise la règle `block_kids_inet` d'un ancien plan de contrôle parental qui n'a jamais fonctionné : SSH vers pfSense bloqué depuis le LAN, rien déployé dans HA. Suppression de l'alias `KID_DEVICES` (il contenait par erreur le Mac Mini `.98`), de la règle désactivée `block_old_ipad`, des fichiers de l'ancien plan (récupérables dans l'historique git) et des comptes pfSense `homeassistant` et `hass_scripter` (groupe admins + clé SSH, jamais utilisés depuis janvier selon les logs d'auth).
- 2026-10-10 : passage à l'alias `INTERNET_BLOQUE` et extension à la Switch, l'iPad et les deux iPhones. Réservation .97 corrigée (nouvelle MAC privée de l'iPhone Xs) et réservation .99 créée (iPhone 14 Pro). Testé sur l'iPhone de Tristan : 0 connexion pendant la coupure, reconnexion immédiate au rétablissement.
- 2026-12-04 : réservation .97 passée sur la MAC matérielle de l'iPhone Xs (`f0:99:b6:3e:48:00`, adresse Wi-Fi privée désactivée sur le téléphone), à la place de `0a:2c:db:47:c7:94`. Ancien bail Kea supprimé (`lease4-del`). Les alias étant par IP, rien à changer côté `INTERNET_BLOQUE` ; .97 n'est pas dans `ENFANTS_MDM` (Xs pas encore inscrit au MDM).
