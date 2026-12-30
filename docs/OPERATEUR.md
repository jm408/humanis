# Humanis · séance unique de préproduction privée

30 décembre 2026 · NO GO public. Le kit prépare une instance vierge. Il ne clone aucune donnée. Utiliser uniquement le corpus synthétique. Le provisionnement réel, la facturation, les essais de bout en bout et le rollback restent à vérifier.

## Décision de dépense avant exécution

Confirmer l'enveloppe disponible sur les deux comptes et le tarif du projet additionnel dans le tableau de bord Supabase. Si un abonnement, une recharge ou une hausse de plafond est nécessaire, interrompre avant apply. Aucun montant ne sera prélevé par le mode plan.

| Poste | Hypothèse de travail en USD hors taxes |
|---|---|
| [Gemini 3.1 Flash Image](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.1-flash-image) | 0,067 par sortie 1K, plus 0,50 par million de jetons d'entrée et 3 par million de jetons texte et réflexion en sortie. Avec 2 000 jetons en entrée et 1 000 en sortie texte, environ 0,071 par résultat, soit 0,568 pour huit ou 0,852 pour douze. À 4K, 0,151 par image seule. |
| [Supabase](https://supabase.com/pricing) | Emplacement Free disponible sous conditions ou projet supplémentaire à partir de 10 USD par mois sur offre payante existante. Confirmer l'organisation et le coût affiché. Aucun changement de forfait automatisé. |
| [Cloud Run](https://cloud.google.com/run/pricing) et [Cloud Build](https://cloud.google.com/build/pricing) | Ordre de grandeur de 0,03 pour 1 000 secondes actives à 1 vCPU et 1 Gio. Dix minutes e2-standard-2 à 0,006 par minute donnent 0,06. |
| [Secret Manager](https://cloud.google.com/secret-manager/pricing) | Cinq versions actives à 0,06 par mois représentent 0,30 avant gratuité. Une reprise ajoute des versions. |

**Scénario indicatif du premier mois** avec douze images en deux campagnes, une compilation et un projet supplémentaire à 10 USD, environ 11,24 USD avant quotas gratuits. Avec un emplacement sans supplément, environ 1,24 USD. Ajouter trafic, journaux, artefacts, stockage, tâches, autres essais, éventuelles reprises et taxes. Le tarif effectif dépend de la région et du compte. Aucun coût réel mesuré. Les tarifs peuvent évoluer.

Fixer des alertes à 50, 80 et 100 % du budget du projet dans [Cloud Billing](https://cloud.google.com/billing/docs/how-to/budgets). Vérifier le palier et les limites dans [AI Studio](https://aistudio.google.com/). Une alerte ne bloque pas la dépense. Le kit limite Cloud Run à deux instances configurées et la file à une tâche simultanée, un envoi par seconde et cinq tentatives. Deux comptes, chacun limité à 50 admissions IA par jour UTC. Les reprises peuvent entraîner plusieurs appels. La campagne hors application est séparée, de un à huit cas par exécution, arrêt à la première erreur remontée. Sans plafond financier effectif, ne pas laisser tourner une campagne sans surveillance.

## Préparer la séance

Sur le poste de travail partagé avec Codex, disposer de Bash, Git, tar, Python 3.10+, Node 22 et du [CLI Google Cloud](https://cloud.google.com/sdk/docs/install) récent. Une session Cloud Shell distante seule ne donne pas les accès locaux à Codex. Utiliser un profil temporaire d'administration, puis une identité limitée pour la recette. Ne transmettre aucune clé dans le chat.

Réunir le compte de facturation GCP existant, le slug d'organisation Supabase, un [jeton de gestion temporaire](https://supabase.com/dashboard/account/tokens) et deux adresses de test distinctes maîtrisées. Avec le service d'envoi par défaut, privilégier deux membres autorisés de l'organisation [Supabase Auth](https://supabase.com/docs/guides/auth/auth-smtp). La création des utilisateurs confirme ces adresses administrativement sans envoi de courriel. Une connexion ultérieure déclenche un lien de connexion.

| Identité | Portée nécessaire |
|---|---|
| Direction, initialisation uniquement | Création de projet sur le parent et utilisation du compte de facturation. Dans le nouveau projet seulement, liaison de facturation, activation des API, mise à jour des labels, création et attribution IAM des identités, clés API, secrets, file, dépôt, soumission Cloud Build, déploiement et IAM Run. Aucun rôle requis sur Humanis de production. |
| Opérateur Supabase | Droit de créer un projet dans l'organisation choisie, administrer Auth et les clés, exécuter les migrations sur le projet vierge. Le jeton personnel hérite des droits du titulaire. Privilégier une organisation de test et révoquer le jeton après la séance. |
| humanis-runtime | secretAccessor sur stage-server, stage-public, stage-testers, stage-gemini seulement. cloudtasks.enqueuer sur la file. iam.serviceAccountUser sur humanis-tasks. |
| humanis-tasks | run.invoker sur humanis-staging. L'agent Cloud Tasks peut créer des jetons pour cette identité. |
| humanis-gemini | Identité dédiée à la [clé d'autorisation](https://cloud.google.com/docs/authentication/api-keys) restreinte à generativelanguage.googleapis.com. Aucun rôle projet général attribué par le kit. |
| Constructeur GCP | Identité Cloud Build par défaut vérifiée dans le nouveau projet, rôle cloudbuild.builds.builder. Vérifier les droits hérités, notamment si l'identité Compute par défaut dispose déjà de rôles étendus. |
| Recette | Lecture des métadonnées projet et run.invoker sur le seul service. Pour la campagne locale uniquement, secretAccessor sur stage-gemini. Pour redéployer, ajouter les droits de soumission de build, lecture des versions de secrets sans le contenu, lecture file, déploiement Run et utilisation du runtime. |

## Commandes de la séance

Sur ce poste, le CLI Google Cloud 596.0.2 a été installé dans `~/.local/opt/humanis` après contrôle de l’empreinte officielle. Le lanceur le détecte automatiquement. Depuis la racine du dépôt propre sur la branche codex/humanis-v1, lancer une seule commande après lecture du budget.

```bash
bash scripts/session.sh apply
```

Le lanceur génère un identifiant à conserver, exécute les tests opérateur, ouvre la connexion Google si nécessaire et liste les comptes de facturation. Vérifier l’identité active avant confirmation. Pour une simulation sans connexion, exécuter `bash scripts/session.sh plan`. La simulation ne provisionne rien. Pour les commandes de maintenance exécutées directement au terminal sur ce poste, initialiser les deux variables suivantes avec l’identifiant conservé.

```bash
export PATH="$HOME/.local/opt/humanis/google-cloud-sdk/bin:$PATH"
export STAGE_PROJECT="humanis-stg-REMPLACER"
```

Le mode plan ne contacte aucun service. Le mode apply demande de recopier le nom cible pour confirmer l'enveloppe, puis le compte de facturation. Il crée le projet GCP, active les API, crée identités, dépôt et file, configure IAM et la clé Gemini. Saisir ensuite le slug, le jeton masqué et les deux courriels séparés par un point-virgule. Ne pas utiliser de transcription terminal ni de débogage HTTP.

Le kit utilise l'[API de gestion Supabase](https://supabase.com/docs/reference/api/introduction) pour créer un projet du même nom à Londres, attendre son démarrage, fermer les inscriptions, appliquer les deux migrations, vérifier cinq tables RLS, le bucket privé et le refus de la fonction de partage au rôle anonyme. Il configure les comptes de test et exécute scripts/check-isolation.sql avec deux identités Auth. Le contrôle vérifie la lecture propriétaire, le refus intercompte et les privilèges, puis annule son insertion. Il ne valide pas les accès Storage réels. Le mot de passe aléatoire de base est conservé dans stage-db-admin sans droit runtime. Les autres valeurs passent par entrée standard vers Secret Manager. Le jeton de gestion reste en mémoire. Les quatre secrets applicatifs sont fixés à une version numérique par révision Cloud Run. Aucun fichier .env requis.

Le déploiement archive le commit Git, construit son image et cible exclusivement humanis-staging en europe-west1. Le script refuse le numéro GCP et la référence Supabase de production, impose le préfixe humanis-stg-, vérifie les labels humanis et supabase, contrôle les membres IAM publics, attend un refus HTTP anonyme puis compare le commit servi au commit local. Si un contrôle échoue, interrompre la recette. Conserver uniquement l'ID GCP, la référence Supabase, l'URL privée, la révision, le commit et l'enveloppe. Révoquer le jeton de gestion. En cas d'échec, les ressources déjà créées peuvent continuer à coûter.

## Reprise et accès privé

```bash
bash scripts/session.sh resume "$STAGE_PROJECT"
```

Utiliser resume uniquement après une interruption sur un projet déjà créé et facturation liée. Si la liaison seule a échoué, vérifier d'abord l'identifiant et le label puis reprendre la liaison dans la console du nouveau projet. La reprise vérifie nom, organisation, région, référence et tables. Elle peut ajouter des versions de secrets et reconstruire l'image. Examiner les clés orphelines après une interruption. Le délai de création IAM peut nécessiter une reprise. Un défaut d'accès Gemini ou de quota ne doit jamais provoquer une recharge automatique.

Pour le navigateur, lancer sur chaque poste autorisé puis ouvrir http://127.0.0.1:8080/ et arrêter par Ctrl+C. Le relais local conserve le jeton Supabase et ajoute l'identité Cloud Run via [X-Serverless-Authorization](https://cloud.google.com/run/docs/authenticating/service-to-service). Il écoute seulement sur la boucle locale. Ne pas l'exposer via un tunnel public. Le destinataire de test doit aussi avoir un relais privé. Ne jamais archiver le lien de partage.

```bash
python3 scripts/preview.py "$STAGE_PROJECT"
```

## Recette à exécuter par Codex après habilitation

```bash
npm ci
npx playwright install chromium
npm run lint && npm test && npm run test:ui
node --import tsx scripts/qualify.ts
# Exécution payante après vérification de l'enveloppe
python3 scripts/campaign.py "$STAGE_PROJECT" 8
# Si les huit premiers résultats et la consommation permettent de poursuivre
python3 scripts/campaign.py "$STAGE_PROJECT" 4 8
```

L'extraction locale produit douze PNG distincts. Le dernier argument facultatif indique le nombre de cas à sauter pour éviter de repayer une série terminée. La campagne relève la durée de chaque appel et son statut dans test-results/campaign-*/results.json. Copier les preuves synthétiques hors test-results avant un nouveau Playwright. Réconcilier le coût avec la consommation du projet dédié pendant la fenêtre. Diviser le coût complet, échecs inclus, par le nombre de sorties acceptées. Si aucune sortie acceptée, laisser le coût unitaire indéterminé.

| Scénario | Critère et preuve attendue |
|---|---|
| Isolation A/B | A importe une image synthétique. B ne voit ni la photo ni les versions, ne peut les modifier ou supprimer avec les identifiants de A. Contrôler aussi les règles Storage. Archiver les codes HTTP sans données privées. |
| Lot interrompu | Importer deux cas, fermer après mise en file, rouvrir, comparer et télécharger. Vérifier deux résultats, archive ZIP lisible, original inchangé par comparaison SHA-256. Simuler une coupure avant envoi et vérifier la reprise manuelle. |
| Capture | Safari iPhone et Chrome Android, deux scans successifs, rotation et quatre marges. Vérifier deux originaux et deux dérivés privés. Vérifier le refus explicite des formats non pris en charge. |
| Partage | Choisir une seule version restaurée. B voit uniquement cette version via le relais. Après révocation ou déplacement de la photo, nouvelle lecture refusée. Contrôler l'absence de notes et de jetons dans les journaux. |
| Fidélité | Portrait et broche, groupe de cinq, couple et jetée, robe et voiture, deux écoliers à vélo, lunettes et chat blanc, dix adultes au mariage, inscription MILL LANE 27, portrait intact avec taches de rousseur, sœurs sur la jetée avec appareil auditif, quai de gare et horloge, mains et archet de la violoniste. Examiner visages, expressions, mains, motifs, couleurs, grain, architecture et texte. Rejeter toute identité ou inscription altérée. |
| Suppression | Compte jetable B uniquement, après fin des tâches. Contrôler suppression Auth, fichiers, albums et versions, puis absence de régression pour A. |
| Mesure | Exécuter scripts/metrics.sql sur la base de test uniquement. Vérifier agrégats, erreurs et absence de données nominatives. Les comptes de recette ne mesurent pas la cible B2C de 10 %. |
| Retour arrière | Déployer deux révisions privées, suspendre la file, relever version et trafic, revenir à la première, vérifier lecture et accès, puis rétablir la révision qualifiée. |

## Arrêt et rollback

Remplacer la valeur de REVISION par une révision vérifiée du service privé. Sur première révision sans prédécesseur garder le service privé et la file suspendue. La suspension ne coupe ni les appels directs ni les travaux en cours. En urgence désactiver la clé dédiée dans le projet de test et arrêter toute campagne locale. Ne pas supprimer de données ni appliquer de migration inverse.

```bash
gcloud tasks queues pause humanis-staging --location=europe-west1 --project="$STAGE_PROJECT"
gcloud run revisions list --service=humanis-staging --region=europe-west1 --project="$STAGE_PROJECT"
bash scripts/staging.sh rollback "${REVISION:?révision privée requise}"
# Après vérification du trafic et des droits
gcloud tasks queues resume humanis-staging --location=europe-west1 --project="$STAGE_PROJECT"
```

Décision RC suspendue jusqu'aux preuves réelles, à la mesure des coûts et à la résolution de tout défaut bloquant. Aucun déploiement public dans ce kit.
