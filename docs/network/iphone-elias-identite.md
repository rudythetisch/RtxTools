# iPhone 14 Pro d'Elias : carte d'identité (avant MDM)

Relevé le 2026-12-05 vers minuit, **en lecture seule** (`cfgutil list/get` par USB sur le MacBook Pro, `ping`/`arp` depuis le LAN). Rien n'a été modifié sur le téléphone. Sorties brutes (IMEI compris) sur le MacBook Pro : `~/CODE/elias-inventaire/` (`identite.txt`, `identite.json`, `apps.txt`, `profils.txt`).

Contexte : étape suivante du [[network/mdm-local|MDM local]], après l'iPad de Cyril et l'iPhone Xs de Tristan.

## Identité

| Champ | Valeur |
|---|---|
| Nom | iPhone 14 pro d'Elias |
| Modèle | iPhone 14 Pro (`iPhone15,2`), 128 Go |
| iOS | 27.2.1 (build 24B156) |
| N° de série | CFCF4JY9PX |
| UDID | `00008120-0005444E36F3C01E` |
| ECID | `0x5444E36F3C01E` |
| Langue | fr-BE |
| SIM | aucune (ICCID et numéro vides) |
| Activation | Activated, appairé au MacBook Pro |
| Code d'accès | ⚠️ **aucun** |
| Sauvegarde iCloud | activée |
| Batterie / stockage | 78 % ; 45,7 Go libres (données 37,9 Go, apps 11,4 Go, autre 15,3 Go) |

## Gestion

| Champ | Valeur |
|---|---|
| Supervisé | ❌ non (`acceptsSupervision` = no : appareil déjà activé, la supervision passe par un effacement) |
| Organisation | aucune |
| Inscrit au MDM | ❌ non |
| Profils de configuration / provisioning | aucun |
| Qustodio | ni profil ni app |

## Réseau

| Champ | Valeur |
|---|---|
| IP | 192.168.10.99 (réservation DHCP pfSense, répond au ping) |
| MAC vue sur le LAN | `de:f0:14:39:bf:cd` (**adresse Wi-Fi privée**, celle de la réservation actuelle) |
| MAC Wi-Fi matérielle | `54:eb:e9:ba:c2:ea` (à mettre dans la réservation .99 après l'effacement, adresse privée désactivée) |
| Bluetooth | `54:eb:e9:ba:d7:83` |
| Coupure actuelle | `switch.internet_iphone_elias` (alias `INTERNET_BLOQUE`, voir [[network/internet-appareils]]) |

## Apps installées (19 apps tierces)

`cfgutil` ne liste que les apps installées par l'utilisateur, pas les apps Apple intégrées. Versions dans `apps.txt`.

| App | Bundle ID | Compte à sauver avant effacement |
|---|---|---|
| Roblox | `com.roblox.robloxmobile` | compte Roblox |
| Fortnite | `com.epicgames.FortniteGame` | compte Epic |
| Epic Games | `com.epicgames.store` | compte Epic |
| Brawl Stars | `com.supercell.laser` | Supercell ID |
| Stumble Guys | `com.kitkagames.fallbuddies` | compte en jeu (lier) |
| RL Sideswipe | `com.psyonixllc.mesa` | compte Epic |
| Royal Kingdom | `com.dreamgames.royalkingdom` | progression liée (Game Center / Facebook) |
| Car Driving Master: Police Race | `com.duck14.superhero.car.jump.mega.ramp` | — |
| Moto X3M | `com.aceviral.motox3mfree` | — |
| YouTube | `com.google.ios.youtube` | compte Google |
| Gmail | `com.google.Gmail` | compte Google |
| Google Chrome | `com.google.chrome.ios` | compte Google |
| RTBF Auvio | `be.rtbf.auvio` | — |
| Bitwarden | `com.8bit.bitwarden` | coffre synchronisé ; autorisée aussi en mode réduit (2026-12-06) |
| JBL One | `com.jbl.oneapp` | autorisée aussi en mode réduit (2026-12-06) |
| SumUp Business | `com.sumup.merchant` | ⚠️ app de paiement professionnelle ; masquée par le MDM depuis le 2026-12-06 (choix de Rudy, pas désinstallée) |
| TimeWarp Scan | `com.timewarp.scan.bluelinefiltertiktok.free` | — |
| Silly Fun Smile Live Wallpaper | `com.silly.fun.smile.live.wallpaper` | 📌 noté par Rudy (2026-12-06) : à réinstaller après l'effacement, son fond d'écran est à refaire |
| Amazon Luna (web app) | `com.apple.WebKit.PushBundle.298B78FE…` | — |

## À relever à la main (non lisible par USB)

- Compte Apple connecté (Réglages → nom en haut) : celui d'Elias ? membre du Partage familial ?
- Localiser activé ou non (Réglages → nom → Localiser).
- Temps d'écran et restrictions de contenu du compte (Réglages → Temps d'écran).
- Comptes de jeux liés à un compte en ligne (tableau ci-dessus).

## Sous MDM (2026-12-06)

Supervisé (Configurator) et inscrit au MDM Maison, IP .99 sur la MAC matérielle `54:eb:e9:ba:c2:ea`. Restrictions, mode réduit et Home Assistant : voir [[network/mdm-local|MDM local]].
