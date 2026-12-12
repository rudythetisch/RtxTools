# Wi-Fi guest et IoT (Deco)

Mis en place le 2026-12-12. Les trois Deco M4R sont en mode AP : ils ne gèrent pas les VLAN et le guest n'a pas de sous-réseau propre.

## Problème

À l'activation du réseau guest, les invités n'avaient pas Internet : `http://1.1.1.1` s'ouvrait, mais aucun nom de domaine.

- Les invités reçoivent leur adresse du DHCP de pfSense, sur le LAN `192.168.10.0/24`.
- L'isolation guest des Deco leur interdit de joindre les appareils du LAN. Seule la passerelle reste accessible.
- Le DNS distribué était AdGuard (`192.168.10.12`), un appareil du LAN, donc bloqué.
- Un DNS public ne dépanne pas : la règle `PUBLIC_DNS` bloque le port 53 vers les plus courants.

## Solution

pfSense reçoit les requêtes DNS et les relaie à AdGuard.

```
client (LAN ou guest) → 192.168.10.1 (DNS Forwarder pfSense) → 192.168.10.12 (AdGuard)
```

### Changements dans pfSense

| Où | Réglage | Avant | Après |
|---|---|---|---|
| Services → DNS Forwarder | Enable | désactivé | activé |
| | Interfaces | | LAN et Localhost |
| | Strict interface binding | | coché |
| | Custom options | | `rebind-domain-ok=/tixhon.be/` |
| Services → DHCP Server → LAN | Serveur DNS | `192.168.10.12` | `192.168.10.1` |

- Le Forwarder relaie vers le DNS système de pfSense, resté sur `192.168.10.12`.
- `rebind-domain-ok` laisse passer les réponses `*.tixhon.be` qui pointent vers des IP locales. Sans lui, la protection anti-rebinding les rejette.
- Aucune règle firewall modifiée : la règle « Default allow LAN to any » couvre les requêtes vers `192.168.10.1:53`.
- Le résolveur Unbound reste désactivé.

## Conséquences

- AdGuard filtre toujours, mais voit les clients DHCP sous l'adresse `192.168.10.1` : plus de statistiques ni de règles `$client` par appareil pour eux. Les machines configurées à la main avec `192.168.10.12` ne changent pas.
- Le DNS des clients DHCP dépend maintenant de pfSense et d'AdGuard.
- Les invités peuvent ouvrir la page de connexion pfSense (`http://192.168.10.1`) : garder un mot de passe solide.
- Les invités ne joignent pas les services `*.tixhon.be`, qu'AdGuard réécrit vers une IP locale.

## Vérifications

Sur le guest, données mobiles coupées :

- un site par son nom (`google.com`) s'ouvre ;
- `http://192.168.10.10:8123`, `http://192.168.10.12`, `http://192.168.10.11:81` et `https://192.168.10.2:8006` échouent.

Vérifié le 2026-12-12 : Internet disponible, pas d'accès au LAN.

Depuis le LAN : `dig @192.168.10.1 google.com` répond, `dig @192.168.10.1 doubleclick.net` renvoie `0.0.0.0`.

## Retour en arrière

1. DHCP LAN : remettre le serveur DNS `192.168.10.12` et appliquer.
2. Attendre le renouvellement des baux, puis désactiver le DNS Forwarder.

L'ordre compte : désactiver le Forwarder d'abord couperait le DNS des appareils.

## Réseau IoT des Deco

Aucun changement dans pfSense. C'est un SSID dédié en 2,4 GHz, utile pour les objets qui n'acceptent que cette bande. En mode AP, il **n'est pas séparé** du LAN et « Device Isolation » n'est pas disponible. Source : [article TP-Link](https://community.tp-link.com/en/home/forum/topic/839316). Non testé ici.
