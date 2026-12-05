# Cooklang-first — V0.9.2.1
Dans Éditeurs, sélectionner une recette puis modifier directement ses sources FR/ES. Pour une nouvelle recette, le formulaire historique peut générer un brouillon; répartir les références @ingrédient{quantité%kg} dans les étapes avant de sauvegarder. Les deux sources doivent partager le même identifiant, les portions et les totaux d'ingrédients. Le profil LF n'est pas un parseur Cooklang complet. L'export original ne redimensionne pas les quantités.
 
Exporter l'index depuis Éditeurs, puis exécuter :
`python backend/recipe_index.py LF-index-v0921.json index.sqlite`
SQLite >= 3.37 requis pour STRICT. Ouvrir index.sqlite avec DBeaver; ne pas éditer ses données dérivées. Les définitions sont dans catalog/entities.json et backend/recipe_index.sql. L'index est un fichier indépendant, reconstruisible; l'import fait confiance aux occurrences du client et ne valide pas indépendamment la syntaxe Cooklang. DuckDB peut lire un export SQLite via son extension sqlite, mais n'est pas requis ni intégré à cette version.
 
Tests : `python -m unittest discover -s backend -p 'test_*.py'`. Vérifier manuellement Safari, les recettes existantes et personnalisées, les exports et le rechargement du serveur. Ne pas utiliser de données réelles ni exposer le serveur HTTP sur Internet.


## V0.9.9.3 — Validation canonique serveur
Installer le moteur avant de publier un plan :
`python -m pip install -r backend/requirements.txt`

Le paquet cooklang-bindings 0.6.0 utilise le parseur de référence Rust cooklang-rs (distribution Python tierce). Les wheels publiées couvrent Linux glibc x86-64/ARM64 et macOS Apple Silicon; Windows et Mac Intel ne sont pas validés. Le serveur de démonstration reste utilisable sans ce paquet, mais la publication transactionnelle exige le moteur natif et échoue sans celui-ci.

Le profil LF conserve l'en-tête scalaire YAML (title, servings, recipe_id, language). La grammaire des étapes est confiée au parseur natif. Les noms d'ingrédients sont résolus contre les libellés FR/ES du catalogue; les alias ambigus, ingrédients inconnus et quantités non résolues sont rejetés. Les totaux des deux langues doivent être identiques par identifiant et dimension. Les unités g/kg, ml/l et unités dénombrables entières sont reconnues; aucune conversion masse-volume-nombre. Les équipements et minuteries sont conservés dans l'index par étape.

La publication vérifie les quantités fournies, reconstruit les titres, étapes et quantités canoniques sur une copie du plan, puis archive les sources originales dans la même transaction. Un écart bloque la publication entière. Les anciens plans restent inchangés; aucune migration rétroactive implicite. L'index dérivé est reconstruisible depuis les sources et le catalogue de référence.

Limites actuelles : stocks, commandes, réceptions et consommation restent en kg; les recettes contenant volume/nombre sont analysables en Python mais ne sont pas publiables en production. Sous-recettes, extensions avancées du langage, unités non listées, quantités approximatives ou non entières en unité de base ne sont pas résolues. Le parseur historique JS de la démo demeure en place. L'éditeur opérationnel et la migration des stocks multi-unités restent à développer. Les tests couvrent les 20 paires de démonstration, la cohérence FR/ES, les dimensions, équipements, minuteries, le rejet transactionnel et le parcours navigateur existant.


### Sous-recettes et prévalidation
Le profil LF accepte la référence canonique `@./REC-SAUCE{500%g}`. Le document référencé doit déclarer `yield_amount: 2` et `yield_unit: kg` dans les deux langues pour un rendement de 2 kg. Le plan JSON porte une bibliothèque `subrecipes` associant chaque identifiant à ses documents `{"fr":"...","es":"..."}`. Les chemins arbitraires ne sont pas lus. La quantité de référence et le rendement doivent appartenir à la même dimension; les quantités étendues sont calculées par fractions exactes, puis validées en unités de base entières. Les cycles, références absentes, incohérences FR/ES et résultats non représentables sont refusés. Les sources utilisées sont archivées par emplacement dans plan_subrecipe_versions (SQLite STRICT, clé étrangère vers recipe_versions). La préparation des sous-recettes reste intégrée au lot parent; pas de stock intermédiaire ni de planification séparée des sous-lots.

L'espace opérations permet aux chefs et gestionnaires de coller deux sources et, facultativement, de charger une bibliothèque JSON de sous-recettes. POST /api/recipes/validate produit un aperçu des quantités normalisées et dépendances sans aucune écriture. La validation ne remplace pas la publication transactionnelle. Les unités explicites du catalogue sont contrôlées. Les unités ml/l/each/un restent réservées à l'analyse; l'inventaire opérationnel, les commandes, le CSV de prix et les rapports historiques demeurent en kg. Le catalogue/units.json distingue ces deux niveaux.
