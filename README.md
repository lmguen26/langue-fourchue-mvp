# La Langue Fourchue — MVP 0.1

Prototype privé. Données entièrement fictives; ne pas utiliser en production.

Ouvrir index.html avec le dossier data/ dans un navigateur. Catalogue JSON maître; 40 fichiers Cooklang FR/ES générés. Planificateur glouton de 20 jours: maximum deux occurrences sur 28 jours, intervalle de 10 jours calendaires et alternance des protéines. Pas de garantie d'optimum global. Deux séries de prix fictifs, coûts et achats semaine 1. Les prix futurs sont supposés constants. Pas de parseur Cooklang natif ni de Siri. Hébergement authentifié à configurer; ne jamais publier de données réelles sur Pages public.

## V0.2
Interface mobile autonome (catalogue embarqué), navigation et lecture vocale selon disponibilité iOS. Notebook Carnets autonome dans notebooks/LF_lab.ipynb, Python standard sans installation. Le catalogue embarqué est un instantané à régénérer si data/catalog.json change. Pages: Settings > Pages > Deploy from a branch > main > /(root). Ne publier que des données fictives. Pour Carnets, télécharger le notebook ou le ZIP depuis GitHub authentifié et ouvrir via Fichiers. Aucun jeton dans le code. Tests Safari/Carnets sur appareil restant à faire.

## V0.3 — Cooklang
The Pages UI loads the 40 `.cook` files at startup, checks IDs, languages, integer servings and matching ingredient quantities across FR/ES, then uses parsed quantities and steps. The embedded JSON remains a fallback and supplies prices and rotation rules. The browser parser is a deliberately limited LF subset (front matter, numeric kg quantities, plain steps), not the official full Cooklang parser. Unsupported syntax triggers an explicit fallback. Export 1 or 4 weeks as `.menu`, using root-relative recipe references and `%servings`; save the menu in the repository root for CLI tests. Notebook remains V0.2. Synthetic fixtures tested; official CookCLI and Safari end-to-end tests pending. Public demo: fictitious data only.

## V0.4 — Approvisionnement
Import CSV simple UTF-8: `date;supplier;ingredient_id;pack_kg;pack_price_cad` (ou virgules avec décimales point). Exemple: `data/supplier_prices_demo.csv`. 42 offres fictives, trois dates, deux fournisseurs. Une offre par date/fournisseur/ingrédient; conflits rejetés, prix positifs, identifiants connus. Le prix minimum par kg brut de la date choisie alimente le moteur; les recettes sans prix sont exclues. Les données restent dans localStorage du navigateur; exporter le CSV pour sauvegarde. Pas de synchronisation, import XLSX/PDF, rendements, arrondi aux caisses, frais de livraison ou contrôle d'équivalence réel. Le CSV ne supporte pas les champs entre guillemets complexes. Notebook Carnets inchangé. Ne pas importer de données confidentielles dans le démonstrateur public. Tests Safari et déploiement à confirmer.
