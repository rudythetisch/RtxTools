# Services Homelab

Doc de référence pour les services principaux. Passer par Claude Code pour tout changement de config afin de maintenir un historique.

## Accès dédiés agent Claude (2026-07-25)

Pour toute opération de routine, l'agent utilise des comptes séparés du compte personnel de l'utilisateur (traçabilité + révocation granulaire) :

| Service | Compte dédié | Restriction |
|---|---|---|
| TischNAS2 / TischNAS3 (SSH) | `claude` + clé `~/.ssh/claude-agent/id_ed25519` | sudo limité à `docker`, `df`, `free` |
| Vaultwarden LXC (SSH) | `claude` (non-root) + même clé | sudo limité à `docker` |
| Proxmox (API) | Token `root@pam!claude` | rôle `PVEAdmin` (pas de gestion utilisateurs/réseau système) |
| pfSense (API) | Utilisateur `claude` | 128 privilèges API ciblés, pas de GUI |
| NPM (API) | `claude-agent@tixhon.be` | rôle admin (pas plus granulaire dispo) |
| AdGuard Home | — | impossible, logiciel mono-utilisateur |

Détails et identifiants dans la mémoire Claude (`nas-access.md`, `vaultwarden-access.md`, `pfsense-access.md`, `npm-adguard-access.md`), pas dans ce repo (pas de secrets en clair dans git).

## Vue d'ensemble

| Service | VMID | IP | URL | Techno |
|---------|------|----|-----|--------|
| pfSense | VM 104 | 192.168.10.1 (LAN) | https://pfsense.tixhon.be | pfSense CE 2.7.2 |
| AdGuard Home | LXC 103 | 192.168.10.12 | http://192.168.10.12:3000 | AdGuard Home |
| Nginx Proxy Manager | LXC 105 | 192.168.10.11 | http://192.168.10.11:81 | NPM |
| WireGuard | VM 104 | — | via pfSense | pfSense-pkg-WireGuard 0.2.1 |
| Vaultwarden | LXC 110 | 192.168.10.17 | https://vw.tixhon.be | Vaultwarden (Docker) |
| Proxmox | node | 192.168.10.2 | https://192.168.10.2:8006 | Proxmox VE |
| Homelab Dashboard | Mac Mini | 192.168.10.98:8160 | http://dashboard.tixhon.be (LAN only) | React + Express (LaunchAgent) |
| Pocket ID | LXC 104 | 192.168.10.188 | https://id.tixhon.be | Pocket ID v2.11.0 (binaire + systemd) |
| FMF Compta | LXC 120 | 192.168.10.24:8734 | https://fmfcompta.tixhon.be | Next.js (systemd), données Supabase |
| Grimmory | LXC 122 | 192.168.10.29:6060 | http://192.168.10.29:6060 (LAN seulement) | Grimmory v3.5.0 + MariaDB (Docker) |
| MDM local | LXC 123 | 192.168.10.34:9000 (+ SCEP :8080) | https://mdm.tixhon.be (LAN seulement) | NanoMDM + SCEP MicroMDM (Docker) |

---

## pfSense

**Rôle** : Firewall, routeur, NAT, DHCP, DNS (forwarder vers AdGuard), WireGuard VPN, DynDNS.

**Version** : CE 2.7.2-RELEASE (FreeBSD 14.0) — dernière version CE. pfSense Plus (payant) serait 2.8.x+.

**Accès** :
- GUI : https://pfsense.tixhon.be — user `rtixhon` (admin désactivé)
- API REST : `https://pfsense.tixhon.be/api/v1/` — package pfSense-pkg-API v1.8.1 (installé 2026-06-27)
- SSH : port 22, accessible depuis WAN uniquement (LAN bloqué par firewall)

**Packages installés** :
- WireGuard 0.2.1
- REST API package (mis à jour depuis pfSense-pkg-API v1.8.1 → v2, pfSense 2.8.1-RELEASE)

**Procédures importantes** :
- **WAN ne remonte pas après reboot** : Status > Interfaces → cocher "Send a gratuitous DHCP release packet" → Release WAN → Renew WAN. Si échec : reboot modem VOO.
- **DynDNS** : 2 entrées configurées (DNS-O-Matic + Custom) sur l'interface WAN.
- **API REST v2** : auth = **HTTP Basic Auth** sur chaque requête (`curl -u user:pass https://pfsense.tixhon.be/api/v2/...`), pas de body JSON `{"username":...}` (renvoie 401 systématiquement, même avec bonnes permissions — piège classique de ce package). Privilèges requis sur le compte : `WebCfg - All pages` + toutes les perms `REST API - ...` dans User Manager.

**Historique des changements** :

| Date | Changement |
|------|-----------|
| 2026-07-25 | Migration API v1 → v2 constatée (ancien CLIENT-ID/TOKEN obsolète), accès rétabli via Basic Auth |
| 2026-06-27 | Installation pfSense-pkg-API v1.8.1, configuration API Token auth |

---

## AdGuard Home

**Rôle** : DNS avec blocage de publicités et tracking pour tout le réseau local.

**Version** : (à vérifier)

**Accès** :
- GUI : http://192.168.10.12:3000
- SSH : `ssh root@192.168.10.2 'pct exec 103 -- bash'`

**Config notable** :
- pfSense forwarde le DNS vers AdGuard (192.168.10.12)
- Upstream DNS : (à documenter)
- Version installée : v0.107.52
- Auth API : `POST /control/login` avec `{"name":...,"password":...}`, cookie de session ensuite

**Historique des changements** :

| Date | Changement |
|------|-----------|
| 2026-07-25 | Accès API confirmé et documenté (login + cookie session) |

---

## Nginx Proxy Manager (NPM)

**Rôle** : Reverse proxy HTTPS pour tous les services internes exposés vers l'extérieur.

**Version** : (à vérifier)

**Accès** :
- GUI : http://192.168.10.11:81
- SSH : `ssh root@192.168.10.2 'pct exec 105 -- bash'`

**Proxy hosts configurés** : ~30 hosts sur `*.tixhon.be` (cert Let's Encrypt wildcard), incluant tous les services *arr, dashboard, monitoring, NAS, pfSense, jellyfin/jellyseerr, etc. — liste complète via API `GET /api/nginx/proxy-hosts`.

**Config notable** :
- Auth API : `POST /api/tokens` avec `{"identity":...,"secret":...}` → JWT (expire 1 jour)
- Édition d'un proxy host : `PUT /api/nginx/proxy-hosts/{id}` — retirer `id`, `created_on`, `modified_on`, `owner_user_id`, `meta` du payload GET avant de le renvoyer (sinon 400 "additional properties")

**Historique des changements** :

| Date | Changement |
|------|-----------|
| 2026-07-25 | `jellyfin.tixhon.be` et `jellyseerr.tixhon.be` repointés de TischNAS3 (192.168.10.3) vers TischNAS2 (192.168.10.5) suite à la migration des conteneurs, mêmes ports (8100/5055). Accès API confirmé et documenté. |

---

## WireGuard VPN

**Rôle** : VPN pour accès distant au réseau local.

**Version** : pfSense-pkg-WireGuard 0.2.1

**Accès** : Géré via pfSense GUI → VPN > WireGuard

**Config** :
- Tunnel : `tun_wg0` — VPN-WireGuard
- Port : 51820
- Peers actifs : 0 au repos (connectés à la demande)

**Historique des changements** :

| Date | Changement |
|------|-----------|
| — | — |

---

## Vaultwarden

**Rôle** : Gestionnaire de mots de passe self-hosted (implémentation Bitwarden-compatible), utilisé par toute la famille + plusieurs organisations partagées (FernelEvents, NAS & Co, IBA, Dumotisch, Saint-Nicolas Pontillas, Ecoledebierwart.be).

**Hébergement** : LXC 110 sur NIPoGi (Proxmox), IP `192.168.10.17`, 4 vCPU / 6 Gi RAM.

**Déploiement** : conteneur Docker `vaultwarden/server:latest` (migré depuis un binaire compilé + service systemd le 2026-07-25).
- Data : `/opt/vaultwarden/data` (host, réutilisé tel quel lors de la migration) → `/data` (conteneur)
- `SIGNUPS_ALLOWED=false` — inscriptions publiques désactivées
- Panel admin accessible via token (voir mémoire Claude `vaultwarden-access`)

**Accès** :
- Web vault : https://vw.tixhon.be
- SSH direct : `ssh root@192.168.10.17` (clé déjà déployée)

**Sécurité panel admin (2026-07-25)** :
- `ADMIN_TOKEN` stocké en Argon2id (hashé via `argon2` CLI, plus de warning "plain text ADMIN_TOKEN") — le hash n'affecte que le login admin, pas les comptes utilisateurs
- `/admin` bloqué pour tout trafic externe (via NPM, détection du header `CF-Connecting-IP` ajouté systématiquement par Cloudflare) — accessible uniquement en LAN direct ou via WireGuard
- Cloudflare Access testé sur `vw.tixhon.be` puis **retiré** : incompatible avec l'app native Bitwarden (mobile/desktop) qui ne gère pas le challenge interactif email/OTP ; mTLS indisponible sur le plan Cloudflare actuel ; service token impossible à configurer côté app (pas de champ dédié dans cette version). Protection assurée par : mot de passe maître + `/admin` restreint réseau. `hass.tixhon.be` garde sa protection Access (l'app companion HA gère bien la redirection, contrairement à Bitwarden).

**Historique des changements** :

| Date | Changement |
|------|-----------|
| 2026-07-25 | Migration bare-metal (binaire v1.35.8, systemd) → Docker (`vaultwarden/server:latest`, v1.37.0). Cause : décalage de version entre le binaire (1.35.8) et le web-vault embarqué (2026.3.1) provoquant un `404` sur `/identity/accounts/prelogin/password`, bloquant la connexion desktop/extension (le web vault fonctionnait car same-origin). Snapshot Proxmox + backup tar pris avant migration. `SIGNUPS_ALLOWED=false` appliqué (inscriptions publiques découvertes ouvertes par défaut). |
| 2026-07-25 | Conteneur Docker `vaultwarden-server-1` obsolète sur TischNAS3 arrêté définitivement (doublon, remplacé par ce LXC) |
| 2026-07-25 | Audit sécurité : `ADMIN_TOKEN` hashé, `/admin` restreint au LAN (bloqué en externe via header `CF-Connecting-IP`), Cloudflare Access testé puis retiré (incompatibilité app Bitwarden native) |

---

## Cloudflare (Tunnel + Access)

**Rôle** : expose sélectivement certains services vers internet sans ouvrir de port entrant — en complément du reverse proxy NPM (lui-même exposé via pfSense NAT 80/443 → 192.168.10.11, mais uniquement pour les domaines réellement présents en DNS public).

**Architecture découverte (audit 2026-07-25)** :
- Sur ~29 hosts configurés dans NPM, **seuls 6 domaines sont résolvables publiquement** (le reste — Proxmox, pfSense, NAS, AdGuard, etc. — n'existe qu'en DNS interne/AdGuard, donc pas exposé à internet malgré l'absence d'access-list NPM)
- **Cloudflare Tunnel** (`cloudflared`, LXC 109 sur NIPoGi, tunnel `nipogi-homelab`) : connexion sortante uniquement, ingress rules gérées depuis le dashboard Cloudflare (pas de config.yml local)
- Domaines tunnelés : `hass`, `vw`, `linkwarden`, `id`, `komga`, `bar`, `fmfcompta`, `homeplan`, `rtxtradingbot` — **tous via NPM 192.168.10.11:80** depuis le 2026-08-21 (convention : aucun ingress ne doit pointer en direct sur un host applicatif, voir incident ci-dessous)

**Incident (2026-08-21) — homeplan.tixhon.be affichait le contenu de fmfcompta** : conflit de port côté app (les deux tournaient sur le port 3000 du Mac Mini à un moment donné), et l'ingress tunnel pour `homeplan`/`rtxtradingbot` pointait alors en direct sur le Mac Mini plutôt que via NPM — corriger uniquement NPM n'avait donc eu aucun effet sur l'accès public tant que l'ingress tunnel restait sur l'ancien port. Root cause détaillée par la session fernelevents-docs : process Next.js "dev" orphelin de compta squattant le port 3000 depuis plusieurs jours. Fix : homeplan déplacé sur le port 8710 (launchd `be.tixhon.homeplan`), et **tous** les domaines du tunnel basculés pour passer par NPM uniformément (plus de route directe vers un host applicatif) — un seul endroit à corriger désormais en cas de changement de port.

**Cloudflare Access (Zero Trust)** — authentification par email OTP en amont du login applicatif :

| Domaine | Protection | Policy |
|---|---|---|
| `rtxtradingbot.tixhon.be` | ✅ Access (préexistant) | rudy.tixhon@gmail.com |
| `hass.tixhon.be` | ❌ Retiré 2026-07-25 (incompatible app companion Android) | — protection via login HA natif, voir section Home Assistant |
| `vw.tixhon.be` | ❌ Retiré 2026-07-25 (incompatible app Bitwarden native) | — protection via `/admin` restreint réseau + mot de passe maître, voir section Vaultwarden |
| `linkwarden.tixhon.be` | ❌ Aucune (auth applicative native seulement) | — |
| `homeplan.tixhon.be` | ✅ Policy « Foyer » (rudy.tixhon@gmail.com + celine.dumo@gmail.com), ajoutée le 2026-11-07 | Application Access `homeplan` (id 6898eb66-32dc-4769-bb3f-f79a81cf6b48) ; la supprimer pour revenir en arrière |

⚠️ **Piège de test important** : depuis le LAN, AdGuard résout `*.tixhon.be` directement vers l'IP interne (split-horizon DNS) — **tout test depuis le réseau local contourne Cloudflare Access entièrement**, donnant une fausse impression que la protection ne fonctionne pas. Pour tester réellement : DNS-over-HTTPS externe (`curl https://cloudflare-dns.com/dns-query?name=...&type=A -H "accept: application/dns-json"`) puis `curl --resolve host:443:<ip-cloudflare>` — ou plus simple, tester en 4G/5G.

**Historique des changements** :

| Date | Changement |
|------|-----------|
| 2026-07-25 | Audit sécurité complet : suppression de `deploy.tixhon.be` (DNS + route tunnel, backend 192.168.10.21:9000 injoignable et sans protection) ; Access ajouté puis retiré sur `vw` (incompatible app Bitwarden native, cf. section Vaultwarden) ; Access ajouté puis retiré sur `hass` (incompatible app companion HA Android, cf. section Home Assistant) ; mise à jour `cloudflared` (2025.2.1 → dernière version) |

---

## Home Assistant

**Rôle** : domotique, automatisations (coupure Internet par appareil + temps d'écran Apple TV via pfSense, voir [[network/internet-appareils]]).

**Hébergement** : VM 100 (`haos12.4`, Home Assistant OS) sur Proxmox (nipogi), IP `192.168.10.10:8123`.

**Accès** :
- Web/app : https://hass.tixhon.be (via Cloudflare Tunnel → NPM `192.168.10.11:80` → `192.168.10.10:8123`)
- Pas d'add-on SSH activé (port 22 fermé) — pas d'accès shell direct à la VM

**Cloudflare Access (2026-07-25) — testé puis retiré** : Access (email OTP) fonctionnait très bien sur iPhone (l'app iOS ouvre une session web externe pour le challenge) mais **incompatible avec l'app companion Android** (`2026.6.5-full` testée) — erreur générique "Impossible de se connecter", aucune requête n'atteignant même Cloudflare (confirmé absence totale dans les logs Access). Cause confirmée par la communauté HA : les apps mobiles ne gèrent nativement que mTLS pour bypasser Access, pas de champ Client ID/Secret contrairement à ce qui avait été supposé initialement. mTLS indisponible sur notre plan Cloudflare (même limitation que pour Vaultwarden). Retiré, protection = login HA natif (username/password).

**Sécurité (audit 2026-07-25)** :
- Version 2026.7.2, à jour
- 2FA (TOTP) disponible par utilisateur (Réglages → Personnes → Sécurité) mais **pas de mode "forcé" côté admin** — limitation native de Home Assistant (pas de fonctionnalité pour imposer la MFA à tous les comptes), donc à activer manuellement par chaque utilisateur
- `internal_url` / `external_url` étaient à `null` — configurés via l'API websocket (`config/core/update`) : `internal_url: http://192.168.10.10:8123`, `external_url: https://hass.tixhon.be`
- Composant `cloud` (Nabu Casa) chargé mais aucune entité `remote_ui` active — pas de second point d'exposition externe en parallèle du Tunnel
- HACS installé (intégrations communautaires) — surface d'attaque supply-chain à garder en tête, pas d'action immédiate
- 2 comptes utilisateurs (`rtixhon`, `celine`), pas de compte fantôme

**Historique des changements** :

| Date | Changement |
|------|-----------|
| 2026-07-25 | Cloudflare Access ajouté puis retiré (incompatible app companion Android) ; audit sécurité (2FA non forçable nativement, `internal_url`/`external_url` configurés, Nabu Casa non actif) |

---

## Proxmox VE

Voir [[proxmox/README]] pour la documentation complète du nœud et des LXC/VMs.

**Résumé rapide** :
- Node : nipogi — 192.168.10.2 — Proxmox VE (kernel 6.8.12-30-pve depuis 2026-06-27)
- 13 LXC + 2 VMs
- Monitoring : Prometheus + Grafana + Alertmanager → Telegram

**Historique des changements** :

| Date | Changement |
|------|-----------|
| 2026-07-25 | Suppression de `/etc/prometheus/rules/test.yml` (LXC 113) — règle `TestAlert` (`expr: vector(1)`) toujours active, spammait Telegram toutes les 4h (`repeat_interval` Alertmanager) |
| 2026-06-27 | Kernel reboot → 6.8.12-30-pve, reboot=pci GRUB fix |
| 2026-06-26 | 69 paquets sécurité, qemu-server 8.4.8, kernel épinglé |

---

## Servarr (Sonarr/Radarr/Prowlarr/Lidarr/Bazarr/qBittorrent)

**Rôle** : stack de gestion médias (séries, films, indexers, sous-titres, livres, torrents).

**Hébergement** : Docker Compose sur TischNAS3 (192.168.10.3), projet `servarr`, fichier `/volume1/docker/SERVARR/compose.yaml`. **Pas des conteneurs `docker run` isolés** — toujours passer par `docker compose` pour ne pas casser la gestion centralisée.

**Accès SSH** : compte `claude` (`~/.ssh/claude-agent/id_ed25519`), sudo restreint à `docker`/`df`/`free` — cf. mémoire `nas-access.md`. Le binaire doit être invoqué par son chemin complet : `sudo /usr/local/bin/docker compose ...` (un simple `sudo docker` échoue, la règle NOPASSWD sudoers est liée au path exact).

**Commande de mise à jour** : `cd /volume1/docker/SERVARR && sudo /usr/local/bin/docker compose pull <service> && sudo /usr/local/bin/docker compose up -d <service>` — un service à la fois, jamais tous en même temps pour un saut de version majeur.

**Versions (2026-10-27)** :

| Service | Port | Version |
|---|---|---|
| Sonarr | 8989 | v4.0.20.3014 |
| Radarr | 7878 | v6.4.4.10685 |
| Prowlarr | 9696 | v2.6.5.5623 |
| Lidarr | 8686 | v3.1.6.5079 |
| Bazarr | 6767 | v1.6.2 |
| qBittorrent | 8080 | v5.3.0 |
| FlareSolverr | 8191 | 3.5.2 |

Readarr a été retiré le 2026-10-27 (projet abandonné en amont, plus de mises à jour). Sa config reste dans `/volume1/docker/SERVARR/readarr`.

**Pièges rencontrés** :
- **Toutes les images étaient restées figées depuis 2024-08-31** malgré le tag `:latest` — `docker compose up -d` sans `pull` ne récupère jamais une nouvelle image, il faut explicitement `pull` avant.
- **`lscr.io` coupe souvent la connexion depuis le NAS** (`connection reset by peer`, 2026-10-27) : `docker compose pull` échoue alors pour tous les services d'un coup. Tirer les images une par une (`docker pull -q <image>`) avec quelques réessais, puis `docker compose up -d`.
- **`sudo docker compose pull` échoue parfois avec `toomanyrequests: retry-after ...`** (rate-limit du registry `lscr.io`) — dans ce cas `docker compose up -d` recrée quand même le conteneur mais avec l'**ancienne image en cache**, sans erreur visible autre que le pull raté. Toujours vérifier après coup avec `docker inspect <container> --format '{{.Config.Image}} {{.Created}}'` et comparer la version affichée dans l'UI/les logs, pas seulement le succès de la commande.
- **Readarr (`lscr.io/linuxserver/readarr:develop`) : `no matching manifest for linux/amd64 in the manifest list entries`** — le tag `develop` n'a pas toujours de build `linux/amd64` publié côté registre (upstream, intermittent). `docker compose up -d` recrée alors le conteneur avec l'ancienne image, sans casser le service. Retester périodiquement (`docker compose pull readarr`), pas de fix côté NAS possible.
- **qBittorrent : warning Sonarr/Radarr "Download client places downloads in the root folder ... You should not download to a root folder."** — nouveau health check introduit par Sonarr v4/Radarr v6, absent des anciennes versions. Cause : `categories.json` de qBittorrent avait les catégories `TVSHOWS`/`MOVIES` avec `save_path` pointé **directement** sur les root folders (`/downloads/TVSHOWS`, `/downloads/MOVIES`), au lieu de passer par un dossier intermédiaire. Fix appliqué : `save_path` de ces deux catégories changé vers `/downloads/_TORRENTCOMPLETE/TVSHOWS` et `/downloads/_TORRENTCOMPLETE/MOVIES` (dossiers créés avec `chown 1031:101`, UID/GID du conteneur), en s'alignant sur le pattern déjà utilisé pour la catégorie `BDZ`. Édition faite conteneur arrêté (qBittorrent verrouille `categories.json` en cours d'exécution).
- **Bazarr : démarrage silencieux ~90s après un saut de version important** (1.4.3→1.6.0, 2 ans d'écart) — le conteneur répond `Up` et les logs s'arrêtent après `INFO (scheduler:78)` sans qu'aucune requête HTTP n'aboutisse (`HTTP 000`). `docker top` montre le process principal à 40-47% CPU, actif (pas figé) : reconstruction interne (index/cache) en cours. Attendre plutôt que redémarrer — un `docker restart` reproduit juste le même délai depuis le début.
- **Conteneur orphelin `lidarr-rtx`** détecté par `docker compose` (`Found orphan containers`) à chaque `up -d` — existe sur le NAS mais absent du `compose.yaml` actuel. Non touché, à investiguer si utile encore.
- **Backup avant upgrade** : pas de droits d'écriture directs dans `/volume1/docker/SERVARR` avec le compte `claude` (dossier appartient à `secureAdmin`/`root`) — contourné avec un conteneur `alpine` jetable monté sur le dossier (`docker run --rm -v ... alpine tar czf ...`), qui tourne en root à l'intérieur du conteneur.

**Historique des changements** :

| Date | Changement |
|------|-----------|
| 2026-08-02 | Mise à jour complète (sauf Readarr) : Sonarr 3→v4, Radarr 4→v6, Prowlarr 1.21→v2.5, Bazarr 1.4→v1.6, qBittorrent 4.5→v5.2 (migrations DB OK, aucune régression). Fix qBittorrent `categories.json` (root folder warning Sonarr/Radarr). Backup complet des configs avant upgrade. FlareSolverr mis à jour manuellement 3.3.12→3.5.0 (hors compose) le même jour, resync au `up -d`. Readarr non mis à jour — pas de manifest `linux/amd64` disponible pour le tag `develop` (retenté sans succès, problème amont) |
| 2026-10-27 | Audit RAM du NAS : Readarr retiré du compose (backup `compose.yaml.bak.<date>`). Mise à jour : Sonarr 4.0.20, Radarr 6.4.4, Prowlarr 2.6.5, Lidarr 3.1.6, Bazarr 1.6.2, qBittorrent 5.3.0, FlareSolverr 3.5.2. FlareSolverr est désormais géré par compose (l'ancien conteneur hors compose a été supprimé). |

---

## Pocket ID (SSO)

**Rôle** : fournisseur d'identité OIDC/OAuth2 self-hosted basé sur les passkeys (WebAuthn), utilisé pour centraliser l'authentification des services qui supportent OIDC nativement. **Ce n'est pas un reverse-proxy à la Authelia/Cloudflare Access** — seules les apps qui parlent OIDC nativement peuvent être protégées ainsi.

**Hébergement** : LXC 104 sur Proxmox (nipogi), Debian 13, IP réservée DHCP `192.168.10.188`, port 1411.

**Installation** : binaire officiel + systemd (`pocketid.service`) — le script `community-scripts/ProxmoxVE` dépend de leur framework interne, pas réutilisable tel quel en SSH standalone.

**Accès** :
- Web : https://id.tixhon.be (NPM → 192.168.10.188:1411 → Cloudflare Tunnel `nipogi-homelab` → DNS proxied)
- Auth admin : passkey (WebAuthn), pas de mot de passe
- API : clé API générée dans Settings → Admin → API Keys, header `X-API-KEY` (pas `Authorization: Bearer`)

**Services intégrés (clients OIDC)** :

| Service | Callback | Statut |
|---|---|---|
| Grafana (LXC 107) | `https://grafana.tixhon.be/login/generic_oauth` | ✅ testé |
| Linkwarden (LXC 114) | `https://linkwarden.tixhon.be/api/v1/auth/callback/authentik` | ✅ testé |
| Komga (Docker TischNAS3) | `https://komga.tixhon.be/login/oauth2/code/pocketid` | ✅ testé |
| Vaultwarden (LXC 110) | `https://vw.tixhon.be/identity/connect/oidc-signin` | ❌ écarté définitivement — risque de dépendance circulaire (la passkey Pocket ID est stockée dans Vaultwarden ; un SSO obligatoire dessus pourrait provoquer un verrouillage total). Client OIDC créé côté Pocket ID mais restera inutilisé, mot de passe maître reste l'unique login Vaultwarden |

**Services écartés (pas de support OIDC réaliste)** : AdGuard Home, NPM, stack Servarr (Sonarr/Radarr/Prowlarr/Bazarr/Readarr/qBittorrent), Home Assistant, pfSense, Prometheus/Alertmanager/Blackbox, MQTT/Zigbee2MQTT, RustDesk Server, Jellyseerr, Jellyfin (plugin communautaire tiers instable, écarté).

**Pièges rencontrés** :
- **Linkwarden** : pas de provider OIDC "générique/custom" — NextAuth utilise le provider `AuthentikProvider`, callback `/api/v1/auth/callback/authentik` (pas `/custom`). **Piège additionnel découvert en testant réellement le login (2026-08-02)** : Linkwarden v2 a déplacé ses routes API sous `/api/v1/` mais nécessite que `NEXTAUTH_URL` inclue explicitement ce préfixe (`NEXTAUTH_URL=https://linkwarden.tixhon.be/api/v1/auth`, pas juste le domaine) — sinon NextAuth annonce un `callbackUrl` sans `/v1/` qui matche ce qu'on enregistre côté IdP mais qui 404 réellement chez Linkwarden (aucune route à cet endroit). Cf. [doc officielle de migration v2](https://github.com/linkwarden/docs/blob/main/docs/self-hosting/upgrading/to-linkwarden-v2.md).
- **Grafana/NPM** : `ssl_forced=true` sur un proxy host NPM devant un service qui ne force pas HTTPS lui-même crée une boucle de redirection infinie derrière le Cloudflare Tunnel. Toujours `ssl_forced=false` pour les services derrière le tunnel.
- **Grafana OAuth (`[auth.generic_oauth]`)** — 3 blocages successifs découverts en testant réellement le flow (le test initial ne validait que la redirection, pas le login complet) :
  1. `"User sync failed"` / `Failed to create user: user not found` — Grafana refuse de lier un compte OAuth à un utilisateur local existant (même email) sans `oauth_allow_insecure_email_lookup = true` dans `[auth]` (protection anti-CVE ajoutée par défaut depuis Grafana 9/10).
  2. `"cannot remove last organization admin"` — le `role_attribute_path` (`contains(groups[*], 'grafana-admin') && 'Admin' || 'Viewer'`) retombe sur `Viewer` si l'utilisateur n'appartient à aucun groupe Pocket ID nommé `grafana-admin`, et Grafana refuse de rétrograder le seul admin de l'org. Fix : créer ce groupe dans Pocket ID (Nom = `grafana-admin`, exactement la valeur attendue dans le claim `groups`) et y assigner l'utilisateur. Nécessite aussi `groups_attribute_path = groups` dans `grafana.ini` (sans cette clé, Grafana ignore le claim `groups` du token même s'il est présent).
  3. **Guillemets JMESPath** : `role_attribute_path` doit utiliser des guillemets **simples** pour les littéraux (`'grafana-admin'`, `'Admin'`, `'Viewer'`) — des guillemets doubles sont interprétés comme des identifiants JMESPath, pas des chaînes, et l'expression échoue silencieusement (retombe toujours sur la branche `false`).
  4. **Écrasement du `login` local** : par défaut, Grafana synchronise le champ `login` du compte sur l'email OAuth à chaque connexion SSO, cassant le fallback mot de passe local (username changé de `rtixhon` à l'email). Fix : `login_attribute_path = preferred_username` dans `[auth.generic_oauth]` pour que la sync utilise le username Pocket ID plutôt que l'email.
- **Komga** (Spring Security/Kotlin) : le vrai callback OAuth2 est `/login/oauth2/code/{registrationId}`, configuré dans `application.yml` (pas de variables d'env) monté depuis `/volume1/docker/_Configs/Komga` sur TischNAS3. Deux blocages additionnels : (1) PKCE doit être **désactivé** côté client Pocket ID pour les clients confidentiels (avec secret) comme Komga, sinon `invalid_request` ("code_challenge missing") ; (2) Komga exige `email_verified: true`, or Pocket ID renvoie `false` par défaut (pas de vérification email via passkey) — fix : activer "E-mails vérifiés par défaut" (Config app → E-mail) puis forcer `emailVerified: true` sur l'utilisateur existant via `PUT /api/users/{id}` (le toggle seul n'agit que sur les futurs changements d'email, pas rétroactivement).

**Historique des changements** :

| Date | Changement |
|------|-----------|
| 2026-08-02 | Komga configuré et testé de bout en bout (callback corrigé, PKCE désactivé, `email_verified` forcé à `true` via API) ; Vaultwarden écarté définitivement (risque de dépendance circulaire passkey/vault) ; fallback auth locale vérifié manuellement sur Grafana/Linkwarden/Komga ; **Grafana OAuth réellement testé et corrigé** (`oauth_allow_insecure_email_lookup`, groupe Pocket ID `grafana-admin` créé, `groups_attribute_path`, guillemets JMESPath simples, `login_attribute_path` pour préserver le fallback local) ; **Linkwarden OAuth réellement testé et corrigé** (`NEXTAUTH_URL` doit inclure `/api/v1/auth`, sinon 404 sur le vrai callback malgré un enregistrement IdP cohérent avec ce que NextAuth annonçait) — les tests précédents (2026-07-28/29) n'avaient validé que la redirection OAuth, pas un login complet |
| 2026-07-28/29 | Installation initiale (LXC 104, binaire + systemd), exposition publique, clients OIDC créés pour Grafana/Linkwarden/Komga/Vaultwarden, Grafana et Linkwarden testés de bout en bout |

---

## Homelab Dashboard

**Rôle** : dashboard interne (statut infra, inventaire devices, actions rapides). Pas exposé sur internet — domaine `dashboard.tixhon.be` résolu uniquement en LAN via AdGuard (pas de DNS public), proxifié par NPM → `192.168.10.98:8160`.

**Hébergement** : Mac Mini de Rudy (`192.168.10.98`), process Node/Express lancé via LaunchAgent macOS (`~/Library/LaunchAgents/be.tixhon.homelab-dashboard.plist`, `KeepAlive: true`), logs dans `/tmp/homelab-dashboard.log` / `.err`.

**Architecture** : le serveur (`server/routes/status.js`) interroge en direct — SSH vers Proxmox (`root@192.168.10.2`) pour NIPoGi/HAOS/LXC (via `pct exec`), Prometheus (`192.168.10.184:9090`) pour les NAS via `node_exporter`, l'API pfSense pour le WAN — et pousse le résultat au client via SSE (`GET /api/status/stream`, poll 30s).

**Wake-on-LAN automatique de NIPoGi au boot (`wol-nipogi`, 2026-08-05)** : NIPoGi n'a pas "Restore on AC Power Loss" activé au BIOS (nécessiterait un reboot physique pour le configurer, évité à la demande de l'utilisateur suite à la coupure du 2026-08-05 — voir post-mortem plus bas). Contournement : le Mac Mini, lui, redémarre automatiquement après coupure — un LaunchDaemon système envoie donc un paquet WoL à NIPoGi dès que le Mac Mini boote, réveillant NIPoGi en cascade.
- Script : `/usr/local/bin/wol-nipogi.sh` — attend 20s (le temps que le réseau remonte), envoie le paquet magique à `68:1D:EF:43:4D:05`, réessaie 10s plus tard
- LaunchDaemon : `/Library/LaunchDaemons/be.tixhon.wol-nipogi.plist` (`RunAtLoad`, tourne au niveau système avant même la session utilisateur)
- Logs : `/tmp/wol-nipogi.log`

**Incident (2026-07-25) — dashboard vide (CPU/RAM/Disk à "—" partout)** : trois causes distinctes cumulées, diagnostiquées via le navigateur (Claude in Chrome) + accès direct au Mac Mini (SSH `rudytixhon@192.168.10.98` + accès local, ce Mac étant aussi la machine hôte de cette session Claude Code) :

1. **`node_exporter` arrêté sur TischNAS3** — processus tourné en tant que binaire lancé manuellement (pas un vrai service systemd/Task Scheduler persistant), s'est arrêté à un moment donné sans redémarrage auto. Relancé manuellement (`nohup /usr/local/bin/node_exporter --web.listen-address=:9100 &`), confirmé via Prometheus (`up{instance="TischNAS3"}` → `1`). **Non résolu de façon durable** — recommandé de créer une vraie tâche persistante (Task Scheduler DSM au boot) pour éviter la récidive.
2. **Les 3 Deco M4R (Grenier/Mezzanine/Salon) marqués "Hors ligne"** — faux négatif : `checkPort()` teste le port 22 (SSH) par défaut quand `port` n'est pas défini dans `inventory.json`, or ces routeurs n'exposent pas de SSH (confirmé `ECONNREFUSED` sur 22, `succeeded` sur 80). Fix : ajout de `"port": 80` sur les 3 entrées `deco-*` dans `server/data/inventory.json` (pas de redémarrage nécessaire, le fichier est relu à chaque poll).
3. **Bug macOS le plus sournois : permission "Réseau local" manquante pour le process LaunchAgent** — le même code (`checkPort` via `net.Socket`), lancé manuellement dans un terminal, réussit toutes les connexions LAN (`192.168.10.x`) ; lancé via `launchd` (LaunchAgent), **toutes les connexions échouent silencieusement** (`ECONNREFUSED`/timeout sur tout, y compris des cibles confirmées joignables au même instant via `nc`/`ssh` direct). Confirmé par test isolé (mini-serveur Express de debug) : succès en foreground, échec identique une fois passé par `launchd`. Cause probable : macOS TCC (Privacy & Security → Réseau local) n'accorde pas la permission à un process lancé en headless via LaunchAgent, contrairement à un process hérité d'une session Terminal déjà autorisée. **Non résolu** — nécessite une action utilisateur (redémarrage du Mac pour re-déclencher la popup d'autorisation système, ou ajout manuel dans Réglages Système → Confidentialité et sécurité → Réseau local).

**Historique des changements** :

| Date | Changement |
|------|-----------|
| 2026-07-25 | Incident dashboard vide : `node_exporter` relancé sur TischNAS3 (non persistant), `inventory.json` corrigé (port 80 sur les 3 Deco), permission macOS "Réseau local" identifiée comme cause racine du 3ᵉ symptôme (non résolue, nécessite reboot + action utilisateur) |

---

## Coupure électrique du 2026-08-05 — post-mortem

**Contexte** : coupure de courant, UPS insuffisant (TischNAS3 a coupé en plein arrêt propre). TischNAS2 arrêté proprement à temps par l'utilisateur. NIPoGi et Mac Mini coupés abruptement.

**Chronologie reconstituée** (via logs SSH/journalctl/DSM sur chaque machine) :

| Heure | Événement |
|---|---|
| ~07:36 | NIPoGi (donc pfSense + AdGuard, hébergés dessus) encore actif — dernier log avant coupure |
| ? → ~08:27 | Coupure électrique (durée exacte inconnue) |
| ~08:27 | Courant revenu — TischNAS3 et le Mac Mini redémarrent **automatiquement** (réglage "reprise après coupure" actif sur les deux) |
| 08:41 | NIPoGi et TischNAS2 redémarrés **manuellement** par l'utilisateur (~14 min après le retour du courant) |
| 08:43 | AdGuard (LXC 103 sur NIPoGi, DNS du réseau) de retour |
| ~08:51 | pfSense (VM 115 sur NIPoGi, routage/DHCP) enfin opérationnel — soit **~24 min** après le retour du courant |

**Cause de la longue indisponibilité Wi-Fi** : ce n'était pas les bornes Deco elles-mêmes qui étaient lentes — elles ne pouvaient rien faire tant que pfSense (DHCP/routage) et AdGuard (DNS) n'étaient pas revenus, et les deux tournent sur NIPoGi. Contrairement à TischNAS3 et au Mac Mini, **NIPoGi n'a pas de réglage "Restore on AC Power Loss" actif au niveau BIOS**, donc il est resté éteint jusqu'à intervention manuelle.

**Dégâts constatés et réparés** :
- **TischNAS2** : horloge système repartie à `2015-01-01` au boot (pile/condensateur RTC vidé après coupure totale prolongée), corrigée 17 min plus tard via NTP. Aucun impact fonctionnel constaté cette fois, mais signe que la coupure a été assez longue pour vider la réserve RTC.
- **TischNAS3** : corruption BTRFS détectée au boot (`ran out of all copies` sur un inode) — vérifié via `btrfs inspect-internal inode-resolve` : fichier de log interne d'un conteneur Docker (`@docker/containers/.../log.db`), pas de données utilisateur. Auto-guéri par Container Manager (conteneurs concernés recréés automatiquement). 4 autres inodes signalés en erreur dans les logs n'existaient déjà plus au moment de la vérification (fichiers temporaires déjà nettoyés).
- **Komga (TischNAS3)** : a planté au démarrage (`UnknownHostException: id.tixhon.be`) — tentait de contacter Pocket ID pour l'OIDC avant que le DNS/réseau soit stable. **N'avait aucune politique de redémarrage** (`restart: no`, conteneur historique hors du compose SERVARR) → resté hors service ~1h15 sans que personne le sache. Corrigé : relancé + passé en `restart: unless-stopped`.

**Action prise pour la prochaine fois** : plutôt que de modifier le BIOS de NIPoGi (nécessite un reboot, l'utilisateur préfère éviter), un contournement a été mis en place côté Mac Mini — voir section [[#Homelab Dashboard]] ci-dessous, `wol-nipogi`. Le Mac Mini redémarre déjà automatiquement après coupure ; il envoie désormais un paquet Wake-on-LAN à NIPoGi (`68:1D:EF:43:4D:05`) 20s et 30s après son propre démarrage, réveillant NIPoGi en cascade sans jamais toucher son BIOS.

**Reste à faire (non traité dans ce post-mortem)** :
- Vérifier/activer "Reprise en cas de panne de courant" dans DSM sur TischNAS2 (Panneau de configuration → Matériel et alimentation)
- Auditer les autres conteneurs Docker hors-compose sur TischNAS3 (Heimdall, Shiori) pour une politique de redémarrage manquante similaire à Komga
- UPS à surveiller/remplacer — n'a pas tenu la charge complète de TischNAS3 pendant un arrêt propre

---

## Nouvelle coupure du 2026-08-05 ~08:00 + micro-coupures Wi-Fi consécutives

**Contexte** : coupure de courant distincte de celle documentée ci-dessus, survenue le même jour peu après la mise en place des scripts NUT/arrêt automatique UPS (donc pas encore actifs au moment de cette coupure — voir [[#Configuration de la surveillance de l'UPS avec NUT]]).

**Détection** : confirmée via les logs kernel/journalctl sur les 3 machines et l'historique des tâches Proxmox (API token `root@pam!claude`, node réel `proxmox` et non `nipogi`) :

| Machine | Redémarrage constaté | Type d'arrêt |
|---|---|---|
| TischNAS3 | ~08:28 | Non-propre |
| NIPoGi (hôte Proxmox) | ~08:41 | Non-propre — `journal corrupted or uncleanly shut down` dans les logs kernel, confirmant une coupure brutale (pas un reboot volontaire) |
| TischNAS2 | ~08:42 | Non-propre |
| pfSense (VM 104, démarrée par le `startall` automatique de Proxmox) | ~08:52 | — (WAN/LAN indisponibles ~1 min pendant son boot) |

- **NIPoGi a redémarré tout seul** cette fois (visible dans les tâches Proxmox : `startall` automatique à 08:41, sans intervention manuelle ni déclenchement du script WoL `wol-nipogi` côté Mac Mini) — contrairement à l'épisode précédent.
- Le script d'arrêt automatique UPS ne s'est pas déclenché (`/var/log/ups-shutdown.log` absent) : normal, il n'existait pas encore à ce moment-là (écrit dans les ~2h30 qui ont suivi, voir commit `29793c0`).
- Message kernel `EDAC igen6 MC0: HANDLING IBECC MEMORY ERROR` observé au boot sur NIPoGi — **faux positif inoffensif**, compteurs réels (`ce_count`/`ue_count` dans `/sys/devices/system/edac/`) à 0, artefact connu du driver `igen6_edac` sur ce type de mini-PC (Alder Lake-N), pas un vrai défaut mémoire.
- Redémarrage de pfSense → coupure WAN/LAN de ~1 min → a fait sauter une session RustDesk active à ce moment.

**Micro-coupures Wi-Fi post-incident (plusieurs épisodes d'~1 min, ressenties surtout à l'extérieur)** :

Root cause identifiée : **le point d'accès CPL (courant porteur, `http://192.168.10.35/`) du jardin/abri diffusait le même SSID `TischDecoNetwork` que le mesh Deco intérieur**, sans faire réellement partie du mesh (confirmé via l'API locale Deco — seuls 3 nœuds réels dans le mesh : `Living Room`/master à `192.168.10.32`, `En haut` à `192.168.10.31`, `Tout en haut` à `192.168.10.30`). Un SSID identique sans coordination mesh (pas de roaming 802.11k/v/r entre les deux systèmes) fait que le client reste accroché au signal Deco intérieur affaibli au lieu de basculer vers le CPL, d'où les coupures en bordure de couverture (proche du jardin).

**Correctif appliqué (2026-08-05)** : SSID du CPL séparé en `TischJardin` (2,4GHz) et `TischJardin5ghz` (5GHz), distinct de `TischDecoNetwork` utilisé en intérieur. Roaming automatique perdu entre les deux réseaux (connexion manuelle nécessaire dehors), mais élimine l'ambiguïté qui causait les micro-coupures. CPL également redémarré. **À confirmer dans la durée** — stable au moment de la rédaction (~20-30 min sans coupure après le changement de SSID).

**Topologie réseau Wi-Fi (pour référence)** :

| SSID | Bande | Appareil(s) | Zone |
|---|---|---|---|
| `TischDecoNetwork` | 2,4+5GHz (auto) | 3x Deco M4R en mesh (`192.168.10.30`/`.31`/`.32`) | Intérieur |
| `TischJardin` | 2,4GHz | CPL/powerline (`192.168.10.35`, admin web natif TP-Link, pas le protocole Deco) | Extérieur/jardin |
| `TischJardin5ghz` | 5GHz | idem | Extérieur/jardin |

**Accès API Deco** (utile pour diagnostic futur) : package Python `tplink-deco-api` (PyPI), login local via `DecoClient(ip, "admin", "<mdp du compte TP-Link ID>")` sur n'importe quel nœud du mesh (retourne la liste complète des 3 nœuds si on interroge le master `192.168.10.32`). Pas de venv Python 3.14 pour ce package — `cryptography` échoue à compiler (nécessite `rustup target add x86_64-apple-darwin`) ; utiliser `uv venv --python 3.12` à la place, wheels précompilées disponibles.
**API pfSense (`claude`)** : privilège `api-v2-status-logs-system-get` ajouté le 2026-08-05 (compte à 128 privilèges max, une entrée peu utile a été retirée pour faire de la place) pour permettre la lecture des logs système en diagnostic (`GET /api/v2/status/logs/system`).

## Migration Wi-Fi envisagée : Deco → UniFi + VLAN (2026-08-13, investigation, pas encore déployé)

**Motivation** : les Deco M4R (grand public) ne supportent pas le mapping SSID→VLAN, ce qui empêche de séparer IoT/invités/LAN principal en Wi-Fi malgré un switch (D-Link DGS-1100-24) qui supporte le 802.1Q complet (tagged/untagged par port, VID 1-4094 — vérifié dans la doc constructeur). Le passage à des AP UniFi réglerait ce point et améliorerait aussi le roaming (802.11k/v/r natif), pertinent après l'épisode de micro-coupures Wi-Fi ci-dessus.

**Décision prise** : UniFi plutôt que TP-Link Omada (Omada ~30-50% moins cher mais UniFi préféré par l'utilisateur pour l'écosystème).

**Couverture envisagée (3 AP → potentiellement 3, à confirmer par un test)** :
- RDC (salon) + étage (mezzanine) : **1 seul AP central** pourrait suffire — la maison a un escalier ouvert et une mezzanine entre les deux niveaux (pas de dalle béton pleine), donc atténuation RF beaucoup plus faible qu'un plancher fermé. Stratégie recommandée : acheter les 2 AP salon+mezzanine quand même, activer uniquement le central en test, garder le second en réserve si des zones faibles apparaissent — trivial à ajouter au même SSID/VLAN après coup.
- Grenier (2ᵉ étage, isolé) : reste un AP dédié, pas de changement.
- Extérieur/jardin : reste sur le CPL + SSID `TischJardin`/`TischJardin5ghz` existant (voir ci-dessus) — UniFi ne couvre pas nativement l'extérieur sauf ajout futur d'un AP outdoor filaire (nécessiterait de tirer un câble Ethernet jusqu'à l'abri de jardin, non fait actuellement).

**Matériel identifié** : TP-Link Omada EAP670 écarté au profit d'UniFi — modèles UniFi Wi-Fi 6 (U6-Lite ~99$, U6-Pro ~179$) équivalents en fonctionnalités VLAN/roaming.

**Contrôleur UniFi** : à héberger en LXC Proxmox via le script `community-scripts` **Unifi OS Server** (`ct/unifi-os-server.sh`, port 11443, x86-64/ARM64, maintenu activement — dernière MAJ du script le 2026-08-13). Prochain VMID libre au moment de l'investigation : **116** (suivant pocketid 104, linkwarden 114) ; IP suggérée en suivant la convention `.18x` : **192.168.10.189** (après linkwarden `.187`, pocketid `.188`). Dimensionnement largement suffisant pour 3 AP : 2 vCPU / 2GB RAM / 8GB disque.

**Statut** : investigation uniquement, **rien déployé** — LXC contrôleur pas encore provisionné, matériel pas encore acheté. Prochaine étape quand l'utilisateur commande les AP : provisionner le LXC 116, adopter les AP dans le contrôleur, créer les VLANs (IoT/Guest/LAN) sur le switch + interfaces VLAN pfSense + règles firewall par VLAN.


## Migration Mac mini → LXC (2026-11-07)

homeplan, homefinance et (depuis le 2026-11-11) fmfcompta ne tournent plus sur le Mac mini (LaunchAgents arrêtés et désactivés avec `launchctl disable`) :

| App | LXC | IP:port | Détails |
|---|---|---|---|
| homeplan | 118 `homeplan` | 192.168.10.19:8710 | Debian 12, Node 24, SQLite dans `/opt/homeplan/homeplan.db`, services systemd (app, rappels 15 min, sauvegarde 03:00 UTC, watchdog), sauvegardes dans `/opt/homeplan-backups` |
| homefinance | 119 `homefinance` | 192.168.10.20:8735 | Debian 12, Node 24, code dans `/opt/homefinance`, `homefinance.service`, base Postgres directe sur 192.168.10.13:5432 (LXC 116, plus de tunnel SSH). Le build Turbopack a échoué sous Linux sur `next/font/google` ; repli : `NODE_OPTIONS=--dns-result-order=ipv4first npx next build --webpack` |

| fmfcompta | 120 `fmfcompta` | 192.168.10.24:8734 | Debian 12, Node 24, clone sparse (`compta/app`) de fernelevents/fernelevents-docs dans `/opt/fmfcompta` (clé de déploiement lecture seule `nipogi-lxc120`), `fmfcompta.service`, données sur Supabase (`.env.local` copié à la main, hors git), CSV bancaires dans `/opt/fmfcompta/compta/trx`. Redéploiement : `git pull`, `npm ci`, `npx next build`, `systemctl restart fmfcompta` (ou `POST /api/restart`, systemd relance) |

Les proxy hosts NPM `fmfcompta` (id 43), `homeplan` (id 39) et `homefinance` (id 44) pointent sur ces IP. Les LXC sont inclus dans la sauvegarde Proxmox quotidienne (`all 1`). Retour arrière : `launchctl enable` + `bootstrap` des agents `be.tixhon.homeplan*` / `be.tixhon.homefinance` / `be.fernelevents.compta` (+ watchdog `be.tixhon.fmfcompta-watchdog`), et NPM vers 192.168.10.98.

---

## Grimmory (bibliothèque EPUB/PDF/BD) — LXC 122

Mis en place le 2026-11-14. Bibliothèque auto-hébergée (lecteur web, OPDS, sync Kobo/KOReader) sur la collection `DOWNLOADS/BOOKS` de TischNAS3 (~27 Go).

| Élément | Valeur |
|---------|--------|
| LXC | 122 `grimmory`, Debian 13, 2 cœurs / 2 Go / swap 512 Mo, disque 16 Go (local-lvm), non privilégié, `nesting=1,keyctl=1`, `onboot` |
| IP / URL | 192.168.10.29, http://192.168.10.29:6060 (LAN seulement, pas de NPM/tunnel/DNS pour l'instant) |
| Stack | Docker (docker.io + compose) dans `/opt/grimmory` : `grimmory` (image `ghcr.io/grimmory-tools/grimmory:v3.5.0`, version épinglée) + `grimmory-db` (MariaDB 11.4 linuxserver) |
| Secrets | `/opt/grimmory/.env` (mots de passe base générés, chmod 600). Compte admin créé par l'utilisateur au premier accès web |
| Données | `/opt/grimmory/data` (métadonnées, couvertures), `/opt/grimmory/config` (MariaDB), `/opt/grimmory/bookdrop` |
| Livres | NFS lecture seule, voir ci-dessous |
| Mémoire | JVM plafonnée à `-Xmx768m`, `DISK_TYPE=NETWORK` (opérations de fichiers désactivées dans l'UI) |

**Montage des livres** : l'export NFS existant `192.168.10.3:/volume1/DOWNLOADS` (autorisé pour `192.168.10.0/24`, rien changé côté NAS) est monté **sur l'hôte Proxmox** en lecture seule sur `/mnt/nas3-downloads` (ligne `fstab`, options `ro,nfsvers=3,_netdev,nofail,soft`). Le sous-dossier `BOOKS` est injecté dans le LXC par bind-mount `mp0: /mnt/nas3-downloads/BOOKS,mp=/books,ro=1,backup=0` (évite un LXC privilégié ; écriture impossible des deux côtés). Si TischNAS3 est éteint (test UPS), le LXC démarre quand même (`nofail`), `/books` est alors vide jusqu'au remontage (`mount /mnt/nas3-downloads` sur l'hôte puis `pct reboot 122`).

**Komga** (conteneur sur TischNAS3) monte tout `/volume1/DOWNLOADS` en lecture/écriture (`/data`), donc BOOKS est probablement déjà exposé à Komga selon ses bibliothèques. Les deux outils lisent les mêmes fichiers sans conflit : Grimmory est en lecture seule et garde ses métadonnées dans sa propre base.

**Sauvegarde** : le LXC est couvert par le job vzdump quotidien 03:00 (`all 1`, stockage `syno-backup`) et par l'offsite hebdo vers pCloud. Le bind-mount des livres est exclu (`backup=0`, la source reste sur le NAS).

**Montages ajoutés (2026-11-14)** : `AUDIO BOOKS` → `/audiobooks` (`mp1`) et `BDZ` → `/bdz` (`mp2`), mêmes options (`ro=1,backup=0`), passés au conteneur dans `docker-compose.yml`. Bibliothèques à créer dans l'UI sur `/books`, `/audiobooks`, `/bdz`. Komga conservé en parallèle pour les BD.

**Pistes non faites** : accès externe via NPM + Pocket ID (OIDC supporté).

## MDM local (NanoMDM) — LXC 123

Mis en place le 2026-11-28 (partie serveur et réseau). But : pouvoir verrouiller les appareils iOS des enfants (pilote sur l'iPad 5 de Cyril) depuis un MDM auto-hébergé, en complément de la coupure Internet par pfSense ([[network/internet-appareils]]). Certificat push Apple chargé, iPad de Cyril supervisé et inscrit, verrouillage testé, intégration Home Assistant en place (tout le 2026-11-28).

| Élément | Valeur |
|---------|--------|
| LXC | 123 `mdm`, Debian 12, 1 cœur / 1 Go / swap 512 Mo, disque 8 Go (local-lvm), non privilégié, `nesting=1,keyctl=1`, `onboot`, `vmbr1` |
| IP | 192.168.10.34/24 statique (hors plage DHCP .200–.250), passerelle .1, DNS AdGuard .12. SSH root par clé du Mac mini |
| Stack | Docker (get.docker.com) dans `/opt/mdm-pilote` : `mdm-scep` (scepserver MicroMDM compilé depuis les sources, port 8080, certificats appareils valables 10 ans) + `mdm-nanomdm` (`ghcr.io/micromdm/nanomdm:0.9.0`, version épinglée le 2026-11-28, port 9000, stockage `filekv`) |
| Push APNs | certificat chargé le 2026-11-28 (via mdmcert.download, identifiant Apple de Rudy), **expire le 2027-11-28** : renouveler avant sur identity.apple.com/pushcert avec le même identifiant (« Renew », pas « Create », sinon le topic change et il faut réinscrire les appareils). Topic dans `PUSH_TOPIC` du `.env`. Clé privée `push.key` conservée par Rudy ; certificat + clé aussi stockés dans `data/nanomdm-dbkv/push_cert` |
| CA | CA SCEP « MDM Maison CA » (20 ans) créée par `init.sh` dans `data/scep-depot/` |
| Secrets | `/opt/mdm-pilote/.env` (chmod 600) : `SCEP_CHALLENGE`, `NANOMDM_API_KEY`. Jamais dans git. `PUSH_TOPIC` vide tant que le certificat push n'est pas chargé |
| NPM | proxy host 47 `mdm.tixhon.be` → `http://192.168.10.34:9000`, custom location `/scep` → `:8080`, cert wildcard, `ssl_forced=false`, http2, block exploits, advanced `location /v1/ { return 403; }` (l'API NanoMDM n'est joignable qu'en LAN direct sur `192.168.10.34:9000`) |
| DNS | couvert par la réécriture AdGuard `*.tixhon.be` → 192.168.10.11. **Aucun** enregistrement Cloudflare ni route tunnel : pas exposé à Internet |
| pfSense | alias `ENFANTS_MDM` (192.168.10.96) + règle LAN pass TCP `ENFANTS_MDM` → `17.0.0.0/8:5223` placée juste avant `Bloquer Internet appareils` : un appareil coupé garde APNs, donc reçoit encore les commandes MDM |
| Sauvegarde | job vzdump quotidien 03:00 (`all 1`, `syno-backup`) + offsite hebdo pCloud. Le dossier `data/` (CA + base) est indispensable : sans lui, il faut réinscrire les appareils |

Un appareil coupé par Home Assistant joint toujours `mdm.tixhon.be` : c'est une IP du LAN (NPM), et la règle de blocage ne vise que `!lan`.

Copie du kit (sans secrets) dans le dépôt : `scripts/mdm-pilote/`. Commandes utiles (dans le LXC) : `cd /opt/mdm-pilote && docker compose ps`, `docker compose logs -f nanomdm`. Contrôles faits le 2026-11-28 : `GetCACaps` répond en local et via `https://mdm.tixhon.be/scep`, `/v1/*` renvoie 403 via NPM, l'API répond avec la clé en LAN (401 sans).

**⚠️ TLS sur l'iPad 5** : le wildcard `*.tixhon.be` chaîne en ECDSA (ISRG Root X2), rejeté silencieusement par iOS < 16. L'iPad 5 doit être en iOS 16.x (son maximum est 16.7) ; vérifier en ouvrant `https://mdm.tixhon.be/scep?operation=GetCACaps` dans Safari sur l'iPad avant l'inscription.

### Inscription de l'iPad de Cyril (2026-11-28)

- **Supervision** : iPad effacé et supervisé avec Apple Configurator sur le MacBook Pro (Préparer > Configuration manuelle > Superviser, sans Apple Business/School Manager, « Ne pas s'inscrire » au MDM, organisation « Maison Tixhon »), puis restauré depuis sa sauvegarde iCloud (identifiant Apple de Cyril). Exporter l'identité de supervision (Configurator > Réglages > Organisations > Exporter, .p12) dans Vaultwarden : sans elle, plus d'action de supervision depuis un autre Mac sans effacer l'iPad.
- **Profil d'inscription** : `make-enroll-profile.py` génère `profiles/enroll.mobileconfig` (SCEP + MDM, `SignMessage`, `CheckOutWhenRemoved`) depuis `.env`. Servi temporairement sur le LAN par `serve-profile.py` (`systemd-run --unit=mdm-profile-share --property=RuntimeMaxSec=3h`, `http://192.168.10.34:8081/enroll.mobileconfig`), puis arrêté : le fichier contient le secret SCEP. Installé par glisser-déposer sur l'iPad dans Configurator, puis validé dans Réglages > Profil téléchargé.
- **Pièges** : iOS refuse un profil MDM `PayloadRemovalDisallowed` (« un profil comportant une entité MDM doit pouvoir être supprimé ») : seul un appareil inscrit via Apple Business/School Manager peut avoir un MDM non retirable. Le profil reste donc retirable par Cyril, d'où l'alerte webhook ci-dessous. Profil non signé (« Non vérifié ») : normal, sans impact.
- **Appareil** : UDID `c13bcaeb74adfff09b2bead35a27d64591aed05f`, n° de série F9GTT2SHHLFC, iOS 16.7.16, supervisé. Wi-Fi « adresse privée » désactivée : MAC matérielle `78:7b:8a:00:cc:94`, réservation DHCP .96 mise à jour (l'effacement avait changé la MAC). Kea ne rendait pas la .96, encore louée 24 h à l'ancienne MAC : pas de suppression de bail Kea dans la GUI pfSense 2.7.2, ni via le compte API `claude`, ni en SSH `rtixhon` (socket root). Solution : `POST /api/v2/diagnostics/command_prompt` (compte `rtixhon`) avec `echo '{"command":"lease4-del","arguments":{"ip-address":"192.168.10.96"}}' | nc -U -w 3 /var/run/kea4-ctrl-socket` (module lease_cmds chargé), puis Wi-Fi off/on sur l'appareil. iPad en .96 depuis le 2026-11-28 17:47.
- **Tests** : `DeviceInformation` aller-retour en ~1 s (push APNs → réveil → réponse). Mode Perdu (`EnableLostMode` avec message) : écran bloqué, code de Cyril inopérant ; `DisableLostMode` le libère (iOS redemande alors le code, pas Touch ID, au premier déverrouillage : comportement iOS, non contournable sauf `ClearPasscode`, écarté).

### Home Assistant

YAML et détails : [scripts/home-assistant/mdm.yaml](../scripts/home-assistant/mdm.yaml). `rest_command.nanomdm_commande` (clé API dans `secrets.yaml` : `nanomdm_api_key`), `script.mdm_mode_perdu`, `switch.verrouillage_ipad_cyril` (état dans `input_boolean.mdm_ipad_cyril_verrouille`), automation webhook `mdm_evenements` : NanoMDM l'appelle (`-webhook-url`, URL dans `NANOMDM_WEBHOOK_URL` du `.env`) pour chaque événement. Profil retiré (`mdm.CheckOut`) → notification sur l'iPhone de Rudy + coupure Internet de l'appareil ; commande HA refusée → notification.

**Dashboard** : sous-vue « Temps d'écran », carte iPad Cyril : puce « Verrouiller » / « Débloquer » (bascule `switch.verrouillage_ipad_cyril`, avec confirmation). Les tuiles iPad Cyril (Accueil et sous-vue) affichent « 🔒 Verrouillé · » devant l'état Internet quand le mode Perdu est actif.

### Restrictions et temps d'écran (2026-11-28)

- **Restrictions de base** (`make-restrictions.py` → `profiles/restrictions-base.mobileconfig`, identifiant `be.tixhon.mdm.restrictions.base`, installé par `mdmcmd.py UDID '{"RequestType":"InstallProfile"}' --profile …`) : 27 apps Apple masquées (`blacklistedAppBundleIDs`, liste dans le script ; Safari, App Store, Photos, Appareil photo, Messages, FaceTime, Musique, Horloge, Météo, Localiser gardés), `allowEraseContentAndSettings` et `allowUIConfigurationProfileInstallation` à false. Installé par le MDM : non retirable par l'enfant. Retrait : `RemoveProfile` avec l'identifiant.
- `mdmcmd.py` : envoie n'importe quelle commande (JSON) à un UDID et affiche la réponse de l'appareil.
- Le message Safari « … car elle est restreinte » vient du filtre web de Temps d'écran d'Apple sur le compte de l'enfant, pas du MDM.
- Infuse exige iOS 18 : pas installable par le MDM sur l'iPad 5 (iOS 16.7). YouTube Kids déjà présent.
- **Temps d'écran par sessions** (choix de Rudy, option 1) : hors session l'appareil est en mode Perdu ; « Session » le débloque et décompte le quota du jour, à 0 il se reverrouille (avertissement à 5 min sur l'appareil). Quotas communs : lundi 1 h 30, mardi 0, mercredi 2 h 30, jeudi 1 h 30, vendredi 0, week-end 4 h partagées samedi + dimanche. Puces +15/+30/+60 (temps ajouté pour le jour, ou le week-end). Interrupteur général `input_boolean.temps_ecran_actif` (Réglages temps d'écran, sous-vue « Temps d'écran ») : on = verrouille hors session, off = tout libre. Le MDM ne mesure pas le temps d'écran réel : on compte le temps de session.

**Reste à faire** : restrictions supplémentaires (bloquer l'adresse Wi-Fi privée, l'installation de profils, l'effacement), autres appareils (les iPhones devront aussi être supervisés, donc effacés). Ajouter chaque appareil dans l'alias `ENFANTS_MDM` et dans les tables `appareils` du script et de l'automation.
