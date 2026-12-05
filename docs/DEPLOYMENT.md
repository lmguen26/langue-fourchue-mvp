# V0.9.6 — déploiement local sécurisé (candidat)
## Poste unique
Python 3.10+ avec SQLite 3.37+. Depuis le dépôt, `python backend/server.py`. Le serveur écoute sur 127.0.0.1 uniquement par défaut. Le code temporaire est affiché seulement si aucune variable LF_PILOT_TOKEN n'est définie. Ne pas utiliser de données réelles avant validation complète.
## Réseau privé
Créer un certificat TLS valide pour le nom utilisé par les clients, avec une autorité approuvée sur leurs appareils. Ne pas contourner les alertes de certificat. Générer un secret avec `python -c "import secrets; print(secrets.token_urlsafe(32))"`, le placer dans LF_PILOT_TOKEN via le gestionnaire de secrets ou l'environnement protégé. Lancer :
```sh
python backend/server.py --host 0.0.0.0 --tls-cert /private/cert.pem --tls-key /private/key.pem
```
Limiter le pare-feu aux appareils autorisés; ne pas exposer Internet. Le serveur refuse les interfaces non-loopback sans TLS. Pas de proxy inverse configuré. HTTP standard Python reste un serveur pilote; aucune protection complète contre les abus réseau, pas de rôles individuels ni sessions. Supabase demeure distinct.
## Administration
```sh
python backend/admin.py verify /private/pilot.sqlite
python backend/admin.py backup /private/pilot.sqlite /private/backup-2026-12-05.sqlite
python backend/admin.py restore /private/backup-2026-12-05.sqlite /private/restored.sqlite
python backend/server.py --db /private/restored.sqlite
```
Restaurer vers un nouveau fichier, arrêter l'ancien serveur avant bascule. Les sauvegardes ne sont pas chiffrées; utiliser un volume protégé, prévoir copies hors machine et essais de restauration. Ne jamais committer de données privées. Automatisation des sauvegardes à configurer via le planificateur du système.
## Validation
```sh
python -m unittest discover -s backend -p 'test_*.py'
python -m pip install -r analytics/requirements.txt
python -m unittest discover -s analytics -p 'test_*.py'
```
Tester Safari/iPad, TLS, refus de jeton invalide, conflits, restauration et intégrité des recettes. Aucun déploiement réel ni test de sécurité complet effectué.
