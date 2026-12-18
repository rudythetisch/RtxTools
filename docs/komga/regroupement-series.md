# Komga — regroupement des séries

État au 2026-12-18. **Rien n'a été déplacé ni modifié** : ceci est un diagnostic et un plan à blanc.

## Installation

- Conteneur Docker `Komga` sur TischNAS3 (pas un LXC), port 25600, image `gotson/komga:latest` construite le 2026-01-29.
- Compose : `/volume1/docker/_Projects/Komga/compose.yaml` ; config et base : `/volume1/docker/_Configs/Komga`.
- `/volume1/DOWNLOADS` monté sur `/data` (lecture/écriture).
- Une seule bibliothèque, `BDZ` (`/data/BDZ/`), scan toutes les 6 h, hash des fichiers activé, corbeille non vidée après scan.
- Exclusions de dossiers : `@eaDir`, `#recycle`, `@Recycle`.
- Grimmory (LXC 122) lit le même dossier BDZ.

## Cause

Pour Komga, chaque dossier qui contient des livres est une série. Aucun réglage de bibliothèque ne fusionne des sous-dossiers (le réglage « one-shots » fait l'inverse, une collection ne retire rien de « All series »). Les dossiers issus des CD (`Alix [HD] (CD1)` … `(CD4)`), `Bonus`, `Hors série`, etc. deviennent donc des séries. Le regroupement passe par les dossiers sur le NAS.

`_Quarantaine` est dans la bibliothèque et non exclu : 48 séries affichées sont des doublons mis de côté.

## Plan à blanc

[plan-regroupement.csv](plan-regroupement.csv), produit par `scripts/bdz/plan_series.py`. Hors quarantaine : **1020 → 821 séries** avec tous les lots, 9582 fichiers déplacés ou renommés (images et fichiers texte compris).

| Lot (colonne `lots`) | Effet |
|---|---|
| `CD` | remonte le contenu des dossiers CDx dans le dossier de la série (les 4 CD d'Alix → `Alix`) |
| `NOM` | retire `[HD]` des noms de dossiers |
| `HS` | remonte `Bonus` / `Hors série` / `Divers` dans la série, avec préfixe `Bonus - ` / `HS - ` / `Divers - ` ; si le parent n'a pas de livres, renomme en `<parent> - Hors série` |
| `TOME` | fusionne les dossiers « un dossier par tome » |
| `TWD` | fusionne les dossiers `TWD Tn` de Walking Dead |

Alertes (colonne `alerte`) :

- `COLLISION` : même nom cible, le second fichier reçoit un suffixe ` (2)`, rien n'est écrasé. Côté livres, seul `Soda` + `Soda [HD]` est concerné (10 fichiers).
- `TOME en double` : même numéro deux fois dans un dossier (Soda, Le Clan des Chimères, Tintin bonus, Ric Hochet, Spirou) ; à vérifier.

Hors plan :

- Les deux packs Star Wars (comics et romans) ont les mêmes sous-dossiers `01 - Pré-République`…, d'où les doublons à l'écran. Option : renommer ces séries dans Komga (titre verrouillé, sans déplacer), ou sortir les romans de la bibliothèque.
- `Albums de films` (Astérix) et `Albums-Films` (Tintin) sont deux contenus distincts.

## Impact

- 55 des 174 progressions de lecture portent sur des fichiers déplacés ; tous ont un hash, Komga devrait les retrouver.
- La liste de lecture « Les mondes d'Aldebaran » est à vérifier après le scan.
- Les favoris Panels qui pointent vers un dossier renommé (ex. `Spirou et Fantasio (CD1)`) seront à recréer.
- Grimmory rescannera les fichiers déplacés.

## Exécution (après accord)

1. Ajouter `_Quarantaine` aux exclusions de la bibliothèque (réversible, aucun fichier touché).
2. Copier la base Komga, puis déplacer les fichiers des lots retenus avec un journal d'annulation, sans suppression ni écrasement (script d'application à écrire).
3. Lancer un scan, vérifier les progressions, puis seulement ensuite vider la corbeille Komga.
