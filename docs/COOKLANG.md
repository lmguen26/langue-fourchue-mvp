# Cooklang-first — V0.9.2.1
Dans Éditeurs, sélectionner une recette puis modifier directement ses sources FR/ES. Pour une nouvelle recette, le formulaire historique peut générer un brouillon; répartir les références @ingrédient{quantité%kg} dans les étapes avant de sauvegarder. Les deux sources doivent partager le même identifiant, les portions et les totaux d'ingrédients. Le profil LF n'est pas un parseur Cooklang complet. L'export original ne redimensionne pas les quantités.
 
Exporter l'index depuis Éditeurs, puis exécuter :
`python backend/recipe_index.py LF-index-v0921.json index.sqlite`
SQLite >= 3.37 requis pour STRICT. Ouvrir index.sqlite avec DBeaver; ne pas éditer ses données dérivées. Les définitions sont dans catalog/entities.json et backend/recipe_index.sql. L'index est un fichier indépendant, reconstruisible; l'import fait confiance aux occurrences du client et ne valide pas indépendamment la syntaxe Cooklang. DuckDB peut lire un export SQLite via son extension sqlite, mais n'est pas requis ni intégré à cette version.
 
Tests : `python -m unittest discover -s backend -p 'test_*.py'`. Vérifier manuellement Safari, les recettes existantes et personnalisées, les exports et le rechargement du serveur. Ne pas utiliser de données réelles ni exposer le serveur HTTP sur Internet.
