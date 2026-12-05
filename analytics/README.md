# Analyse hors ligne V0.9.5
Depuis la racine :
```sh
python backend/server.py --backup /chemin/snapshot.sqlite
python -m pip install -r analytics/requirements.txt
python analytics/report.py /chemin/snapshot.sqlite /chemin/nouveau-rapport --index /chemin/index.sqlite
```
Omettre --index si indisponible. Le dossier de rapport doit être nouveau. Utiliser une sauvegarde cohérente, pas une copie brute du fichier WAL actif. Les exports sont privés, à garder hors du dépôt public. Les coûts sont théoriques, pas des coûts facturés. L'index Cooklang est dérivé et doit correspondre au catalogue étudié. Aucune marge ni valorisation comptable calculée. Les prix manquants produisent un coût de recette nul au sens SQL (NULL), jamais zéro.
Tests : `python -m unittest discover -s analytics -p 'test_*.py'`.
