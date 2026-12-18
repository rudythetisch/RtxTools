#!/usr/bin/env python3
"""BDZ — plan dry-run de regroupement des séries Komga (un dossier de livres = une série).
Ne touche à rien. Usage: plan_series.py files.tsv plan.csv
(files.tsv = 'taille<TAB>./chemin' produit par find sur le NAS)
Colonnes: ancien, nouveau, lots, alerte.
Lots: CD (dossiers CDx), NOM (retrait de [HD]), HS (Hors série/Bonus/Divers remontés),
TOME (un dossier par tome), TWD (dossiers TWD Tn)."""
import sys, csv, re, unicodedata, collections

BOOKS = ('.cbz', '.cbr', '.cb7', '.pdf', '.epub', '.zip', '.rar')
CD = re.compile(r'\s*\((?:CD ?\d+|\d ?DVD)\)', re.I)
HS = {'hors serie': 'HS', 'bonus': 'Bonus', 'divers': 'Divers'}

def fold(s):
    s = unicodedata.normalize('NFD', s.lower())
    return ''.join(c for c in s if not unicodedata.combining(c)).strip('_ ')

def map_dir(parts, has_books):
    """-> (nouveaux composants, préfixe de fichier, lots)"""
    out, prefix, lots = [], '', set()
    for i, c in enumerate(parts):
        if c == '_Quarantaine':
            return parts, '', set()
        m = CD.search(c)
        if m:
            lots.add('CD')
            if c[m.end():].strip():          # "X (CD2) - Sous-titre": simple enveloppe
                continue
            c = c[:m.start()]
        n = re.sub(r'\s*\[HD\]', '', c).strip()
        if n != c.strip():
            lots.add('NOM')
        if out and fold(n) == fold(out[-1]):
            continue
        if n.startswith('TWD T'):
            lots.add('TWD'); continue
        if out and re.search(r'\b(T|Tome)[ -]*\d+', n) and fold(out[-1]).split(' (')[0] in fold(n):
            lots.add('TOME'); continue
        if i == len(parts) - 1 and fold(n) in HS and out and has_books('/'.join(out)):
            lots.add('HS'); prefix = HS[fold(n)] + ' - '; continue
        if i == len(parts) - 1 and fold(n) in HS and out:    # parent sans livres: nom explicite
            lots.add('HS'); n = f'{out[-1]} - {n.strip("_ ")}'
        out.append(n)
    return out, prefix, lots

def main(src, dst):
    files = []
    for line in open(src, encoding='utf-8', errors='surrogateescape'):
        size, p = line.rstrip('\n').split('\t', 1)
        p = unicodedata.normalize('NFC', p[2:])
        name = p.rsplit('/', 1)[-1]
        if '@eaDir' in p or name in ('Thumbs.db', '.DS_Store'):
            continue
        files.append((int(size), p))
    book_dirs = {p.rsplit('/', 1)[0] for _, p in files if '/' in p and p.lower().endswith(BOOKS)}
    # dossiers qui auront des livres après les lots sans HS
    mapped = {'/'.join(map_dir(d.split('/'), lambda _: False)[0]).lower() for d in book_dirs}
    has_books = lambda d: d.lower() in mapped

    rows, taken = [], {p.lower(): s for s, p in files}
    for size, p in sorted(files, key=lambda f: f[1]):
        if '/' not in p:
            continue
        d, name = p.rsplit('/', 1)
        parts, prefix, lots = map_dir(d.split('/'), has_books)
        if not lots:
            continue
        pre = '' if prefix and fold(name).startswith(fold(prefix[:-3])) else prefix
        new = '/'.join(parts + [pre + name])
        if new == p:
            continue
        alert = []
        if new.lower() in taken:
            alert.append('COLLISION même taille' if taken[new.lower()] == size else 'COLLISION')
            stem, dot, ext = new.rpartition('.')
            n = 2
            while f'{stem} ({n}){dot}{ext}'.lower() in taken:
                n += 1
            new = f'{stem} ({n}){dot}{ext}'
        taken[new.lower()] = size
        rows.append([p, new, '+'.join(sorted(lots)), alert])

    # même numéro de tome deux fois dans un dossier après fusion
    def num(path):
        d, name = path.rsplit('/', 1)
        m = re.match(r'(?:Tome |T)(\d+(?:\.\d+)?)\b', name, re.I)
        return (d.lower(), float(m[1])) if m and path.lower().endswith(BOOKS) else None
    moved = {r[0] for r in rows}
    final = [r[1] for r in rows] + [p for _, p in files if '/' in p and p not in moved]
    count = collections.Counter(filter(None, map(num, final)))
    for r in rows:
        if num(r[1]) and count[num(r[1])] > 1:
            r[3].append('TOME en double')

    with open(dst, 'w', newline='', encoding='utf-8', errors='surrogateescape') as f:
        w = csv.writer(f)
        w.writerow(['ancien', 'nouveau', 'lots', 'alerte'])
        w.writerows(r[:3] + [' / '.join(r[3])] for r in rows)

    after = {r[0]: r[1] for r in rows}
    books = [p for _, p in files if p.lower().endswith(BOOKS) and '/' in p]
    series = lambda ps: len({p.rsplit('/', 1)[0] for p in ps if not p.startswith('_Quarantaine/')})
    print('séries hors quarantaine: avant', series(books), 'après', series([after.get(p, p) for p in books]))
    print('fichiers déplacés:', len(rows))
    print('lots:', dict(collections.Counter(r[2] for r in rows)))
    print('alertes:', dict(collections.Counter(a for r in rows for a in r[3])))

if __name__ == '__main__':
    main(*sys.argv[1:3])
