# Exploitation locale
Depuis la racine du dépôt, `python backend/launch.py` lance le serveur de test et ouvre le navigateur. Conserver le terminal ouvert; copier le code local dans l'onglet SQLite. Aucun compte cloud ni installation pip pour le serveur.
 
Pour un lancement planifié, configurer un service utilisateur ou le planificateur de tâches avec le chemin absolu de Python et du script backend/server.py. Ce guide ne crée pas de service automatiquement. Pour les tablettes, suivre DEPLOYMENT.md et configurer TLS et le réseau privé.
 
Planifier quotidiennement (exemple de commande, adapter les chemins absolus) :
```sh
python backend/backup_daily.py --db /private/pilot.sqlite --directory /private/backups --days 30
```
Le script crée une copie vérifiée, puis supprime uniquement les fichiers de sauvegarde LF correspondant au format prévu et plus anciens que la rétention. Utiliser une destination protégée; une copie hors machine demeure nécessaire. Tester une restauration régulièrement avec backend/admin.py. Le diagnostic SQLite est consultable dans l'interface connectée. Le code partagé reste un accès administrateur pilote; les rôles individuels ne sont pas encore implémentés. Aucun usage commercial avant validation.
