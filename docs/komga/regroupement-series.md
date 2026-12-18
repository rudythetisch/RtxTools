# Komga — regroupement des séries

État au 2026-12-18 : **regroupement appliqué** (tous les lots, accord de Rudy). Les sections « Cause » et « Plan » décrivent la situation avant application.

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

## Plan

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

## Résultat

- 9582 fichiers déplacés ou renommés, sans écrasement ([journal](journal-20261218.csv)).
- 821 séries, 7361 livres ; `Alix` = une série de 37 livres.
- 166 des 174 progressions de lecture conservées ; les 8 autres portaient sur des copies de `_Quarantaine`, désormais exclue.
- Komga v1.24.1. Médias en erreur : 61, comme avant.
- Dossiers vidés : supprimés s'ils étaient vides ; ceux qui ne contenaient que des caches sont dans `_Quarantaine/regroupement-20261218-dossiers-vides`.
- Corbeille Komga vidée ensuite (voir plus bas).
- Favoris Panels vers d'anciens dossiers à recréer.

## Revenir en arrière

Sur TischNAS3, `/volume1/docker/_Configs/Komga/regroupement-20261218/` contient la copie de la base (`db-backup/`), le plan, le journal et `apply_series.py`.

1. `docker stop Komga`
2. `apply_series.py --undo <BDZ> journal.csv` (dans un conteneur avec Python, BDZ et ce dossier montés, `PYTHONUTF8=1`)
3. Restaurer `database.sqlite` et `tasks.sqlite` depuis `db-backup/`, en retirant les fichiers `-wal` et `-shm` actuels.
4. `docker start Komga`

## Ajouter des BD ensuite

Mettre tous les albums d'une série directement dans le dossier de la série : chaque sous-dossier redevient une série.

## Star Wars et Watchmen (appliqué le 2026-12-18)

[Plan](plan-starwars-watchmen.csv) et [journal](journal-starwars-watchmen.csv) : 367 fichiers, aucune collision.

- `Star Wars (Comics)` (131 livres) et `Star Wars (Romans)` (228), l'ère en préfixe des fichiers ; `Watchmen` (14).
- Après scan : **799 séries**, 7361 livres, corbeille vide, 166 progressions de lecture (les 8 de `_Quarantaine` sont parties avec la corbeille).
- Retour arrière : annuler d'abord `journal-sw.csv` puis `journal.csv` ; la base d'avant cette étape est dans `db-backup-2/`.
- `_Comics/Star Wars` (collection « Star Wars Comics Complete ») garde ses sous-séries : ce sont des titres distincts.
