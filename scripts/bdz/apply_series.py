#!/usr/bin/env python3
"""Exécute un plan niveau fichiers (plan_series.py). Jamais d'écrasement ni de suppression de fichier.
Usage: apply_series.py [--dry] ROOT plan.csv journal.csv parking_vides
       apply_series.py --undo ROOT journal.csv
Les dossiers vidés par le plan sont supprimés s'ils sont vides, ou déplacés dans ROOT/parking_vides
s'il n'y reste que des caches (@eaDir, Thumbs.db, .DS_Store)."""
import sys, os, csv, unicodedata

CACHE = {'@eaDir', 'Thumbs.db', '.DS_Store'}
nfc = lambda s: unicodedata.normalize('NFC', s)
ENC = dict(encoding='utf-8', errors='surrogateescape', newline='')

def makedirs(path, owner):
    """Crée les dossiers manquants avec le propriétaire du dossier d'origine."""
    if os.path.isdir(path):
        return
    makedirs(os.path.dirname(path), owner)
    os.mkdir(path)
    os.chmod(path, owner.st_mode & 0o7777)
    try: os.chown(path, owner.st_uid, owner.st_gid)
    except PermissionError: pass

def undo(root, journal):
    with open(journal, **ENC) as f:
        rows = list(csv.DictReader(f))
    for r in reversed(rows):
        if r['statut'] not in ('OK', 'PARKING', 'RMDIR'):
            continue
        a, n = os.path.join(root, r['ancien']), os.path.join(root, r['nouveau'])
        if r['statut'] == 'RMDIR':
            os.makedirs(a, exist_ok=True)
        elif os.path.lexists(n) and not os.path.lexists(a):
            os.makedirs(os.path.dirname(a), exist_ok=True)
            os.rename(n, a)
        else:
            print('non annulé:', r['nouveau'])

def apply(root, plan, journal, parking, dry=False):
    real, realdir = {}, {'': ''}
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x != '@eaDir']
        rel = os.path.relpath(d, root)
        rel = '' if rel == '.' else rel
        realdir.setdefault(nfc(rel), rel)
        for f in files:
            p = os.path.join(rel, f)
            real[nfc(p)] = p
    with open(plan, **ENC) as f:
        rows = list(csv.DictReader(f))
    def target(n):
        """Réutilise le dossier existant même si sa normalisation Unicode diffère."""
        d, name = os.path.split(n)
        if d not in realdir:
            realdir[d] = os.path.join(target(os.path.dirname(d)), os.path.basename(d))
        return os.path.join(realdir[d], name)
    emptied, counts = set(), {}
    with open(os.devnull if dry else journal, 'x' if not dry else 'w', **ENC) as f:
        w = csv.writer(f)
        w.writerow(['ancien', 'nouveau', 'statut'])
        def log(a, n, st):
            w.writerow([a, n, st]); f.flush()
            counts[st.split()[0]] = counts.get(st.split()[0], 0) + 1
        for r in rows:
            src = real.get(r['ancien'])
            if src is None:
                log(r['ancien'], r['nouveau'], 'SKIP absent'); continue
            dst = target(r['nouveau'])
            a, n = os.path.join(root, src), os.path.join(root, dst)
            if os.path.lexists(n):
                log(src, dst, 'SKIP existe'); continue
            if not dry:
                try:
                    makedirs(os.path.dirname(n), os.stat(os.path.dirname(a)))
                    os.rename(a, n)
                except OSError as e:
                    log(src, dst, f'ERR {e}'); continue
            log(src, dst, 'OK')
            d = os.path.dirname(src)
            while d:
                emptied.add(d); d = os.path.dirname(d)
        if not dry:
            # du plus profond au moins profond
            for d in sorted(emptied, key=lambda x: -x.count('/')):
                p = os.path.join(root, d)
                if not os.path.isdir(p):
                    continue
                left = os.listdir(p)
                if not left:
                    os.rmdir(p); log(d, '', 'RMDIR')
                elif set(left) <= CACHE:
                    q = os.path.join(parking, d)
                    while os.path.lexists(os.path.join(root, q)):
                        q += ' (2)'
                    makedirs(os.path.dirname(os.path.join(root, q)), os.stat(root))
                    os.rename(p, os.path.join(root, q)); log(d, q, 'PARKING')
    print(counts)

if __name__ == '__main__':
    a = sys.argv[1:]
    if a[0] == '--undo':
        undo(*a[1:])
    else:
        dry = a[0] == '--dry'
        apply(*a[dry:], dry=dry)
