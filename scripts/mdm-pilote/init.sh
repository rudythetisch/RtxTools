#!/bin/sh
# Initialisation unique : crée la CA SCEP (data/scep-depot/ca.pem + ca.key)
set -e
cd "$(dirname "$0")"
[ -f .env ] || { echo "Copie d'abord .env.example en .env et remplis-le."; exit 1; }
mkdir -p data/scep-depot data/nanomdm-dbkv
if [ -f data/scep-depot/ca.pem ]; then
  echo "CA déjà présente, rien à faire."; exit 0
fi
docker compose build scep
docker compose run --rm --entrypoint scepserver scep ca -init -depot /depot \
  -organization "MDM Maison" -common_name "MDM Maison CA" -years 20
ls -l data/scep-depot
echo "CA créée. SAUVEGARDE le dossier data/ : sans lui, il faut réinscrire les appareils."
