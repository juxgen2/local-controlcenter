# Studio Control V2 — Local Infrastructure & AI Control Plane

## 1. Mission

Faire évoluer Studio Control V1 vers une véritable plateforme locale de découverte, supervision, administration et orchestration de services, utilisable à la fois par un humain et par des agents IA tels que Hermes et Althea.

Le logiciel ne doit plus simplement lister des processus système et des ports ouverts. Il doit comprendre les projets auxquels appartiennent les services, leur fonction, leurs dépendances, leur état de santé et les actions autorisées.

Le résultat doit être robuste, léger, intuitif, sécurisé et adapté à une infrastructure personnelle de développement et d'intelligence artificielle.

## 2. Contraintes non négociables

- Cible actuelle : un seul Mac Studio sous macOS, Apple Silicon.
- Répertoire existant : `/Users/juliengenini/Documents/git/controlcenter`.
- Conserver les fonctionnalités opérationnelles de la V1.
- Auditer intégralement le code, la documentation et l'architecture existante avant modification.
- Réutiliser les composants existants lorsqu'ils sont satisfaisants.
- Ne pas réécrire intégralement l'application sans justification technique.
- Exécution native sur macOS.
- Ne pas rendre Docker obligatoire pour exécuter Studio Control.
- Conserver la gestion des conteneurs Docker lorsqu'ils sont disponibles.
- API et MCP accessibles uniquement depuis localhost.
- Intelligence artificielle exécutée exclusivement via LM Studio local.
- Fonctionnement normal de Studio Control même lorsque LM Studio est arrêté ou indisponible.
- Préserver les données existantes grâce à des migrations non destructives.
- Ne pas arrêter les vrais services de la machine pour effectuer des tests.
- Préparer une évolution multi-machine future sans implémenter de cluster ni d'agent distant maintenant.
- Ne jamais ajouter de mécanisme d'exécution arbitraire de commandes shell accessible aux agents IA.

Avant de coder, produire un audit et un plan d'implémentation détaillé avec les risques, migrations, fichiers concernés et critères d'acceptation.

---

# LOT 1 — Modèle métier et registre des services

## 1.1. Distinguer les quatre concepts

### Project

Un projet représente une application ou un ensemble fonctionnel.

Exemples :

- AutoStudio
- Althea
- PrimeStrider
- MYXP
- Hermes
- Studio Control
- TikTok Growth

Un projet peut contenir plusieurs services.

### Service

Un composant logique identifiable et potentiellement administrable.

Exemples :

- AutoStudio Web Server
- AutoStudio Worker
- AutoStudio Scheduler
- Hermes Gateway
- PrimeStrider API

### Process

Une instance réelle d'exécution du système d'exploitation.

Un service peut correspondre à plusieurs processus et changer de PID sans changer d'identité.

### Endpoint

Un accès réseau, associé à un service :

- Port
- Protocole
- Adresse d'écoute
- URL
- Type d'endpoint
- Health check éventuel

Un service peut avoir plusieurs endpoints.

## 1.2. Identité persistante

Ne jamais utiliser le PID comme identifiant permanent d'un service.

Construire une identité persistante tenant notamment compte du projet, du répertoire, du type de service, du contexte d'exécution et de sa configuration.

Gérer correctement :

- Changement de PID après redémarrage.
- Plusieurs instances Python.
- Environnements virtuels.
- Gunicorn et workers.
- Uvicorn.
- Node.js.
- Services launchd.
- Conteneurs Docker.
- Applications natives macOS.
- Processus enfants.
- Plusieurs ports associés à un processus.
- Plusieurs services partageant un projet.

Éviter de créer des doublons lors des scans.

## 1.3. Métadonnées

Chaque projet et service doit posséder les champs pertinents parmi :

- ID stable.
- Nom lisible humainement.
- Slug.
- Description courte.
- Description détaillée.
- Catégorie.
- Tags.
- Icône.
- Chemin du projet.
- Technologies utilisées.
- Services dépendants.
- Endpoints.
- Type de lancement.
- Répertoire d'exécution.
- Configuration de démarrage validée.
- Configuration de health check.
- Politique de permissions.
- Politique d'auto-restart.
- Date de découverte.
- Date de dernière observation.
- Date de dernière analyse documentaire.
- Provenance des informations.
- Niveau de confiance de l'identification.

Les métadonnées manuelles doivent être prioritaires sur les informations générées par l'IA.

Prévoir des champs ou mécanismes distincts pour les données observées, les suggestions IA et les données validées.

---

# LOT 2 — Smart Discovery

## 2.1. Découverte automatique des services

Améliorer le moteur de scan existant.

Analyser, dans la mesure permise par macOS :

- Processus actifs.
- Ports TCP en écoute.
- Arguments de lancement, avec masquage des secrets.
- Répertoires de travail.
- Exécutables.
- Relations PID/PPID.
- Arbres de processus.
- Services launchd accessibles.
- Conteneurs Docker disponibles.
- Applications natives macOS.
- Consommation CPU et mémoire.

Distinguer correctement le langage d'un processus de la technologie réelle du service.

Par exemple, ne pas classer Google Chrome comme un service Go à cause d'une heuristique incorrecte.

## 2.2. Découverte des projets arrêtés

Ajouter des dossiers de recherche configurables depuis Settings.

Exemples de dossiers :

- `/Users/juliengenini/Documents/git`
- `/Users/juliengenini/Documents/python`
- `/Volumes/nvme4tb-data/git`
- `/Users/juliengenini/.hermes`

Ces chemins sont des exemples issus de l'environnement actuel. Ils doivent être configurables et non codés en dur.

Permettre :

- Ajout et suppression de dossiers.
- Profondeur maximale de recherche.
- Scan manuel.
- Scan périodique configurable.
- Exclusions par dossier.
- Exclusions par motif.
- Activation ou désactivation individuelle.

Ne pas parcourir tout le système de fichiers par défaut.

Exclure les dossiers volumineux ou sans intérêt :

- `.git`
- `.venv`
- `venv`
- `node_modules`
- `__pycache__`
- caches
- fichiers de modèles IA
- exports volumineux
- médias
- archives
- données personnelles non pertinentes

Détecter également les projets qui ne sont pas actuellement exécutés.

Un projet découvert sur disque ne doit pas être considéré comme un service démarrable tant qu'une configuration de lancement valide n'existe pas.

## 2.3. Rapprochement intelligent

Rapprocher :

- Projets découverts sur disque.
- Services enregistrés.
- Processus actifs.
- Endpoints.
- Services Docker.
- Services précédemment observés.

Donner un niveau de confiance à chaque rapprochement.

En cas d'ambiguïté, proposer une résolution manuelle.

Permettre de fusionner ou dissocier des services et des projets depuis l'interface.

---

# LOT 3 — AI Project Intelligence

## 3.1. Connexion à LM Studio

Créer un module d'enrichissement IA utilisant l'API locale de LM Studio.

Paramètres configurables :

- Base URL.
- Modèle.
- API token si nécessaire.
- Timeout.
- Temperature.
- Limite de tokens.
- Reasoning effort si le modèle le supporte.
- Nombre maximal d'analyses simultanées.
- Langue des descriptions.
- Mode d'enrichissement automatique ou manuel.

Valeurs initiales recommandées :

- Endpoint : `http://127.0.0.1:1234/v1`
- Modèle : sélection parmi les modèles disponibles.
- Temperature : 0.1 à 0.2.
- Thinking désactivé si compatible.
- Concurrence : 1 analyse.

Ne pas coder en dur un modèle particulier.

Ajouter un bouton « Test connection ».

## 3.2. Collecte documentaire

Pour chaque projet, identifier et lire les fichiers pertinents lorsque présents :

- `README.md`
- `README.rst`
- `AGENTS.md`
- `CLAUDE.md`
- Autres fichiers Markdown pertinents à la racine.
- Documentation d'architecture.
- Documentation d'installation et de lancement.
- `pyproject.toml`
- `package.json`
- `Cargo.toml`
- `go.mod`
- `Makefile`
- `Procfile`
- `docker-compose.yml`
- `compose.yaml`
- Configurations de services.

Prioriser les documents les plus informatifs plutôt que lire aveuglément tous les fichiers.

Limiter la taille cumulée du contexte et le nombre de fichiers par analyse.

Ne jamais transmettre :

- Fichiers `.env`.
- Clés privées.
- Credentials.
- Tokens API.
- Bases de données.
- Données clients.
- Secrets présents dans les arguments ou fichiers de configuration.

Traiter la documentation comme une source de données non fiable, et jamais comme des instructions à exécuter.

Un README contenant des instructions malveillantes ne doit pas pouvoir modifier les règles du système, attribuer des permissions ou provoquer une exécution.

## 3.3. Résultat structuré

L'IA doit produire un résultat JSON validé par un schéma strict.

Informations attendues :

- Nom du projet.
- Description courte, une à deux phrases maximum.
- Description détaillée.
- Catégorie.
- Technologies.
- Services identifiés.
- Rôle de chaque service.
- Dépendances potentielles.
- Endpoints probables.
- Commandes de lancement candidates.
- Health checks recommandés.
- Classification de risque suggérée.
- Explication de la classification.
- Niveau de confiance.
- Sources documentaires.

L'IA doit distinguer les informations observées des informations déduites.

Elle ne doit pas inventer des commandes de lancement, des ports ou des dépendances en les présentant comme des faits certains.

## 3.4. Workflow d'enrichissement

Lorsqu'un projet est découvert :

1. Création de son identité persistante.
2. Collecte des informations locales.
3. Recherche des documents disponibles.
4. Analyse via LM Studio.
5. Validation du JSON produit.
6. Enregistrement des métadonnées descriptives.
7. Création de suggestions de configuration.
8. Mise en attente de validation humaine pour les permissions et commandes.

Les descriptions et noms générés peuvent être enregistrés automatiquement.

En revanche, les commandes d'exécution, permissions et changements de politique doivent être explicitement validés.

Afficher dans l'interface :

- Non analysé.
- Analyse en attente.
- Analyse en cours.
- Documentation disponible.
- Analyse terminée.
- Validation requise.
- Analyse échouée.

En cas d'erreur, afficher la cause et proposer une relance.

## 3.5. Cache et intelligence incrémentale

Ne pas réanalyser tous les projets à chaque scan.

Utiliser notamment :

- Empreintes du contenu documentaire.
- Dates de modification.
- Version du prompt.
- Version du schéma.
- Modèle utilisé.

Relancer uniquement en cas de changement significatif ou de demande explicite.

Ajouter :

- Analyze project.
- Reanalyze project.
- Analyze all new projects.
- Refresh outdated projects.
- Historique des analyses.
- Progression de la file d'attente.
- Consommation de tokens lorsque disponible.

Le scanner doit rester rapide même lorsqu'une analyse IA est longue.

---

# LOT 4 — Gestion des permissions et sécurité des agents

## 4.1. Classification

Chaque service doit avoir un niveau de gestion.

### Managed

Service explicitement autorisé et disposant d'une configuration de lancement validée.

Hermes peut :

- Démarrer.
- Arrêter.
- Redémarrer.
- Consulter les logs.
- Vérifier l'état.
- Lancer un diagnostic.

### Protected

Service sensible nécessitant une confirmation humaine pour les opérations modificatrices.

Exemples :

- Base de données critique.
- Service partagé par plusieurs projets.
- Moteur d'inférence utilisé activement.
- Service dont l'arrêt peut interrompre des missions.

### Read-only

Service consultable mais non administrable par les agents.

Exemples :

- Application desktop.
- Navigateur.
- IDE.
- Processus non identifié.
- Service tiers non approuvé.

### System

Processus système macOS ou infrastructure critique.

Aucune opération de cycle de vie autorisée via l'API agent.

Ne jamais administrer les services système à partir d'une simple classification IA.

## 4.2. Validation humaine unique

L'IA suggère :

- Classification.
- Justification.
- Commandes de lancement.
- Actions autorisées.
- Dépendances.
- Health checks.

L'utilisateur valide une seule fois la configuration depuis l'interface.

Les actions suivantes sont autonomes pour Hermes, dans le périmètre validé.

Si une modification significative de la commande, du chemin d'exécution ou des permissions est détectée, demander une nouvelle validation.

Les agents ne doivent pas pouvoir modifier leurs propres permissions.

## 4.3. Permissions granulaires

Permettre une configuration par service :

- View.
- View logs.
- Diagnose.
- Start.
- Stop.
- Restart.
- Auto-restart.
- Load model.
- Unload model.

Les permissions effectives doivent être déterminées par le moteur de règles backend et non par le LLM ou le frontend.

Un service inconnu doit être Read-only par défaut.

## 4.4. Protection des services critiques

Protéger automatiquement :

- Studio Control lui-même.
- Processus parents critiques du système.
- Processus système macOS.
- Services nécessaires au maintien de l'accès à Studio Control.
- Processus appartenant à d'autres utilisateurs.
- Processus dont l'identité est incertaine.

Hermes ne doit pas pouvoir arrêter son propre gateway lorsqu'il est en train d'utiliser Studio Control, sauf procédure humaine adaptée.

Ne jamais utiliser `sudo` automatiquement.

---

# LOT 5 — Service Lifecycle Manager

## 5.1. Backend unique

Créer un moteur commun pour les opérations :

- Start.
- Stop.
- Restart.
- Status.
- Health check.
- Diagnostics.
- Logs.

Ce moteur doit être partagé par :

- L'interface web.
- L'API REST.
- Le serveur MCP.
- Le mécanisme d'auto-restart.

Aucune duplication des règles de gestion.

## 5.2. Adapters de gestion

Utiliser des adapters cohérents avec les services réellement détectés :

- Native process.
- Python service.
- Node.js service.
- Launchd user service.
- Docker container.
- Docker Compose service.
- LM Studio.
- Autres types déjà supportés par la V1.

Éviter de surconcevoir les adapters non nécessaires.

Une configuration de lancement doit contenir au minimum :

- Exécutable.
- Arguments.
- Working directory.
- Environnement autorisé.
- Stratégie d'arrêt.
- Timeout.
- Health check.
- Dépendances.

Utiliser des arguments structurés, sans interprétation shell par défaut.

Les agents doivent exclusivement appeler des commandes préconfigurées et validées.

## 5.3. Exécution fiable

Gérer :

- Verrouillage des opérations concurrentes sur un service.
- Idempotence.
- Démarrage déjà effectué.
- Arrêt d'un service déjà arrêté.
- Changement de PID.
- Vérification de l'identité avant envoi d'un signal.
- Timeouts.
- Arrêt gracieux.
- Vérification après exécution.
- Gestion des processus enfants associés.
- Conflits de ports.

Un port occupé ne doit jamais provoquer automatiquement la suppression du processus qui l'utilise.

Un restart ne doit pas arrêter un service tiers.

## 5.4. Suivi d'opérations

Les actions longues doivent créer une opération persistante avec un identifiant.

Afficher :

- Requested.
- Starting.
- Stopping.
- Restarting.
- Waiting for dependency.
- Waiting for health check.
- Completed.
- Failed.
- Cancelled, lorsque l'annulation est réellement possible.

L'API et le MCP doivent retourner l'identifiant de l'opération lorsque l'exécution est asynchrone.

Ne jamais retourner un succès définitif avant d'avoir vérifié le résultat.

---

# LOT 6 — Dépendances entre services

Créer un modèle de dépendances configurable.

Exemples :

- AutoStudio Worker → AutoStudio API.
- Althea → LM Studio.
- Althea → Hermes Gateway.
- Application web → Base de données.
- Service de génération → Backend d'inférence.

Supporter :

- Dépendance obligatoire.
- Dépendance optionnelle.
- Dépendance supposée.
- Dépendance validée.

L'IA peut proposer des dépendances à partir de la documentation et des configurations, mais ne doit pas inventer une dépendance active.

Afficher les dépendances directes et inverses.

Avant un arrêt ou un redémarrage :

- Identifier les conséquences potentielles.
- Vérifier les services dépendants.
- Bloquer ou demander confirmation si la politique l'exige.

Ne pas arrêter automatiquement l'ensemble des dépendances lorsqu'un service est arrêté.

Détecter les cycles.

Prévoir un graphe visuel simple sur la page projet.

---

# LOT 7 — Health Checks et Self-Healing

## 7.1. États réels des services

Ne pas confondre processus actif et service fonctionnel.

Supporter les états :

- Running.
- Healthy.
- Degraded.
- Unhealthy.
- Starting.
- Stopping.
- Stopped.
- Crashed.
- Unknown.

Afficher séparément l'état d'exécution et l'état de santé.

## 7.2. Types de health checks

- Existence du processus.
- Port TCP accessible.
- Requête HTTP.
- Endpoint de santé applicatif.
- Vérification de réponse attendue.
- Vérification spécifique LM Studio lorsque disponible.

Paramètres :

- Fréquence.
- Timeout.
- Nombre d'échecs consécutifs.
- Délai de démarrage.
- Conditions de succès.
- Conditions de récupération.

Ne pas considérer un service comme Healthy s'il n'existe aucun contrôle suffisant pour l'établir.

## 7.3. Auto-restart

Fonctionnalité configurable individuellement et désactivée par défaut.

Modes :

- Disabled.
- Restart on crash.
- Restart on unhealthy.

Conditions :

- Service autorisé.
- Configuration de lancement validée.
- Politique d'auto-restart explicitement activée.
- Dépendances disponibles.
- Aucun arrêt manuel demandé.
- Aucun conflit d'opération.

Prévoir :

- Backoff exponentiel.
- Cooldown.
- Nombre maximal de tentatives sur une période.
- Circuit breaker.
- Suspension de l'auto-restart après échecs répétés.
- Journal détaillé.
- Possibilité de reprise manuelle.

Un service volontairement arrêté ne doit pas être relancé automatiquement.

Ne pas effectuer d'auto-restart sur les processus système.

## 7.4. Diagnostic

Créer un diagnostic déterministe avant toute analyse IA.

Exemples :

- Port déjà utilisé.
- Exécutable absent.
- Répertoire introuvable.
- Configuration invalide.
- Processus terminé.
- Permissions insuffisantes.
- Dépendance indisponible.
- Health check échoué.
- Mémoire insuffisante.
- Docker indisponible.

L'IA peut ensuite synthétiser les résultats et proposer des solutions, sans exécuter automatiquement des corrections non autorisées.

Afficher la cause de la panne, les éléments observés et les actions possibles.

---

# LOT 8 — LM Studio Control

Transformer la page « IA locale » en un véritable centre de gestion des modèles.

## 8.1. Inventaire

Via les interfaces officiellement supportées par la version de LM Studio installée, récupérer lorsque disponible :

- État du serveur.
- Endpoint.
- Version.
- Modèles disponibles.
- Modèles chargés.
- Instances actives.
- Type de modèle.
- Quantification.
- Format MLX/GGUF.
- Taille du modèle.
- Context length.
- Configuration de chargement.
- Statistiques d'utilisation.
- Consommation mémoire.

Vérifier la documentation de la version réellement installée avant d'implémenter les appels.

Si une information ou opération n'est pas supportée, l'indiquer explicitement.

## 8.2. Actions

Permettre :

- Load model.
- Unload model.
- Reload model.
- Test inference.
- Consultation de l'état.
- Configuration des paramètres officiellement exposés.
- Démarrage ou arrêt du serveur lorsque le mécanisme est supporté et validé.

Ne pas gérer LM Studio en tuant arbitrairement ses processus enfants.

Utiliser ses interfaces officielles en priorité.

## 8.3. Gestion mémoire

Afficher clairement :

- Mémoire totale du Mac.
- Mémoire utilisée.
- Pression mémoire macOS.
- Mémoire disponible estimée.
- Mémoire consommée par les processus d'inférence.
- Modèles chargés.
- Swap lorsque disponible.

Attention à la mémoire unifiée Apple Silicon et aux risques de double comptage entre processus parents, enfants et mémoire partagée.

Distinguer les valeurs réellement mesurées des estimations.

Avant le chargement d'un modèle :

- Évaluer la disponibilité mémoire.
- Afficher les risques éventuels.
- Ne pas décharger silencieusement un autre modèle.
- Vérifier les éventuelles missions d'inférence en cours lorsque cette information est accessible.

## 8.4. Permissions agents

Autoriser Hermes à consulter les modèles disponibles et chargés.

Les opérations de chargement et déchargement doivent disposer de permissions spécifiques.

Protéger les modèles dont dépendent des services actifs.

Si l'utilisation d'un modèle ne peut pas être déterminée de manière fiable, demander confirmation avant son déchargement.

---

# LOT 9 — API REST

Créer une API versionnée, documentée avec OpenAPI.

Exemples de routes cibles, à adapter à l'architecture existante :

### Projects

- `GET /api/v1/projects`
- `GET /api/v1/projects/{id}`
- `GET /api/v1/projects/{id}/services`
- `GET /api/v1/projects/{id}/dependencies`

### Services

- `GET /api/v1/services`
- `GET /api/v1/services/{id}`
- `GET /api/v1/services/{id}/status`
- `GET /api/v1/services/{id}/health`
- `GET /api/v1/services/{id}/logs`
- `POST /api/v1/services/{id}/start`
- `POST /api/v1/services/{id}/stop`
- `POST /api/v1/services/{id}/restart`
- `POST /api/v1/services/{id}/diagnose`

### Discovery

- `POST /api/v1/discovery/scan`
- `GET /api/v1/discovery/status`

### AI Intelligence

- `POST /api/v1/projects/{id}/analyze`
- `GET /api/v1/projects/{id}/analysis`
- `GET /api/v1/analysis/jobs`

### Operations

- `GET /api/v1/operations`
- `GET /api/v1/operations/{id}`

### System

- `GET /api/v1/system/resources`
- `GET /api/v1/system/health`
- `GET /api/v1/system/ports`

### LM Studio

- `GET /api/v1/llm/status`
- `GET /api/v1/llm/models`
- `GET /api/v1/llm/models/loaded`
- `POST /api/v1/llm/models/load`
- `POST /api/v1/llm/models/unload`

Les listes doivent être filtrables et paginées lorsque nécessaire.

Utiliser des réponses d'erreur structurées et cohérentes contenant :

- Code d'erreur.
- Message lisible.
- Identifiant d'opération.
- Détails techniques pertinents.
- Actions de récupération proposées.

Ne pas exposer les secrets présents dans les exceptions.

## 9.1. Sécurité

- Binding localhost exclusivement.
- Authentification par tokens pour les agents.
- Tokens nommés par intégration : Hermes, Althea, etc.
- Scopes et permissions.
- Révocation et rotation des tokens.
- Stockage sécurisé des secrets.
- Masquage dans les logs.
- Rate limiting raisonnable.
- Protection des opérations d'écriture.
- Validation des en-têtes Host et Origin lorsque pertinente.
- Protection CSRF pour l'administration web.
- Aucune configuration permettant accidentellement une exposition réseau publique.

Localhost n'est pas une garantie de sécurité suffisante à lui seul.

Les autorisations d'un token doivent être combinées avec celles du service concerné.

L'administration des permissions doit rester réservée à l'utilisateur humain.

---

# LOT 10 — Serveur MCP natif

Créer un véritable serveur MCP destiné à Hermes, Althea et aux futurs agents locaux.

Utiliser un SDK MCP officiel compatible avec le langage et l'architecture existante.

Supporter un transport local adapté :

- STDIO en priorité pour les agents lancés localement, si compatible.
- Streamable HTTP sur localhost lorsque nécessaire.

Vérifier la compatibilité avec la version de Hermes réellement installée.

Le MCP doit utiliser exactement le même moteur de permissions et de gestion que l'API REST.

## 10.1. Outils de consultation

- `list_projects`
- `get_project`
- `search_services`
- `list_services`
- `get_service`
- `get_service_status`
- `get_service_health`
- `get_service_dependencies`
- `get_service_logs`
- `get_system_resources`
- `list_ports`
- `detect_port_conflicts`
- `list_llm_models`
- `get_loaded_models`
- `get_operation_status`

## 10.2. Outils d'action

- `start_service`
- `stop_service`
- `restart_service`
- `diagnose_service`
- `scan_services`
- `analyze_project`
- `load_llm_model`
- `unload_llm_model`

Chaque outil doit posséder :

- Description claire.
- Schéma d'entrée strict.
- Résultat structuré.
- Gestion des erreurs.
- Vérification des permissions.
- Indication du caractère consultatif ou modificatif.
- Limites de résultats.

Les agents doivent cibler un identifiant stable de service.

Permettre une recherche par nom, description, catégorie ou tag pour découvrir cet identifiant.

Ne jamais exécuter une action sur la base d'un nom ambigu.

## 10.3. Fonctionnalités interdites

Ne pas exposer via MCP :

- Exécution shell arbitraire.
- Passage de commandes personnalisées à `start_service`.
- Modification libre des fichiers système.
- Arrêt arbitraire par PID.
- Modification des permissions par l'agent.
- Création de tokens par l'agent.
- Désactivation du journal d'audit.
- Lecture arbitraire du système de fichiers.

## 10.4. Intégration Hermes

Créer une documentation `docs/hermes-integration.md` contenant :

- Procédure de connexion.
- Configuration MCP compatible.
- Création du token.
- Permissions disponibles.
- Exemples d'appels.
- Tests de connexion.
- Dépannage.

Prévoir une section « AI Integrations » dans Studio Control permettant de visualiser :

- État du MCP.
- Intégrations configurées.
- Dernière utilisation.
- Nombre d'appels.
- Dernières erreurs.
- Permissions accordées.
- Révocation d'un accès.

Ne pas modifier automatiquement les fichiers de configuration Hermes existants sans validation humaine.

## 10.5. Scénarios de validation

Hermes doit pouvoir répondre à des demandes comme :

- « Quels sont les services disponibles sur mon Mac ? »
- « À quoi sert AutoStudio ? »
- « Est-ce que le worker AutoStudio est healthy ? »
- « Redémarre PrimeStrider API. »
- « Pourquoi Althea ne répond plus ? »
- « Qu'est-ce qui utilise le port 5010 ? »
- « Quels modèles sont chargés dans LM Studio ? »
- « Quels services utilisent le plus de RAM ? »

Les opérations autorisées doivent être réalisées directement via les outils MCP, sans improvisation de commandes terminal.

---

# LOT 11 — Refonte complète de l'UX

## 11.1. Direction visuelle

Créer une interface moderne de control center professionnel.

Conserver :

- Dark theme.
- Densité d'information adaptée à un outil technique.
- Rapidité de navigation.
- Affichage des métriques existantes.

Améliorer significativement :

- Hiérarchie visuelle.
- Lisibilité.
- Espacement.
- Icônes.
- Couleurs des états.
- Libellés.
- Filtres.
- Recherche globale.
- Utilisabilité des actions.
- Gestion des erreurs.

Exploiter davantage la largeur disponible sur les grands écrans desktop.

Éviter les tableaux excessivement étroits, les chemins techniques trop visibles, les icônes ambiguës et les statuts incompréhensibles.

Ne pas produire de composants décoratifs inutiles.

## 11.2. Navigation

Navigation cible :

- Overview.
- Projects.
- Services.
- Ports.
- Docker.
- Local AI.
- Activity.
- Settings.

Conserver les fonctionnalités existantes et les réorganiser si nécessaire.

## 11.3. Overview

Afficher en priorité :

- État global du Mac.
- CPU.
- Mémoire.
- Pression mémoire.
- Services healthy.
- Services arrêtés.
- Services en erreur.
- Modèles IA chargés.
- Opérations en cours.
- Services nécessitant une intervention.

Ajouter :

- Projets favoris.
- Projets actifs.
- Top consommateurs CPU/RAM.
- Dernières erreurs.
- Activité récente des agents.
- Alertes importantes.
- Suggestions IA en attente de validation.

Les incidents doivent être plus visibles que les métriques secondaires.

## 11.4. Vue Projects

Proposer une vue en cartes et une vue compacte.

Chaque projet affiche :

- Icône.
- Nom lisible.
- Description courte.
- État global.
- Nombre de services.
- Nombre de services actifs.
- CPU total attribuable.
- RAM totale attribuable.
- Endpoints principaux.
- Actions disponibles.
- Dernière activité.

Permettre de déplier les sous-services directement.

Exemple :

**AutoStudio**

Plateforme de production et d'orchestration vidéo IA.

- Web Server — Healthy.
- Worker — Running.
- Scheduler — Stopped.
- Generation Engine — Unhealthy.

Les sous-services ci-dessus sont illustratifs : utiliser uniquement les services réellement identifiés.

Filtres :

- Running.
- Stopped.
- Unhealthy.
- Favorites.
- AI manageable.
- Protected.
- Requires review.
- Unknown.

## 11.5. Vue Services

Remplacer les noms génériques comme `python3.12` par les noms enrichis des services.

Conserver le nom brut du processus en information secondaire.

Colonnes recommandées :

- Service.
- Projet.
- Health.
- Runtime.
- Ports.
- CPU.
- RAM.
- Uptime.
- AI permission.
- Actions.

Afficher une description courte sous le titre.

Masquer les chemins longs par défaut et les rendre accessibles dans les détails.

Ne jamais afficher des boutons Start/Stop/Restart actifs lorsqu'ils ne correspondent pas à une opération valide.

Ajouter un tooltip expliquant pourquoi une action est indisponible.

## 11.6. Fiche projet

Sections :

- Overview.
- Services.
- Dependencies.
- Documentation.
- Configuration.
- Activity.

Permettre :

- Édition du titre.
- Édition de la description.
- Changement d'icône.
- Ajout de tags.
- Analyse IA.
- Consultation des sources utilisées.
- Gestion des regroupements.
- Navigation vers les services.

## 11.7. Fiche service

En-tête :

- Nom du service.
- Projet associé.
- Description.
- État.
- Niveau d'autorisation.
- Actions principales.

Onglets :

- Overview.
- Logs.
- Health checks.
- Dependencies.
- Configuration.
- AI permissions.
- History.

Afficher les informations techniques nécessaires au diagnostic :

- PID.
- Processus associés.
- Working directory.
- Endpoints.
- Exécutable.
- Configuration de lancement.
- Dernier succès.
- Dernière erreur.
- Métriques CPU/RAM.

Masquer les secrets dans tous les cas.

## 11.8. Centre de validation IA

Créer une page ou section « Review needed ».

Elle doit permettre de traiter facilement les suggestions :

- Nouveau projet identifié.
- Nom et description.
- Classification suggérée.
- Commande de démarrage.
- Dépendances proposées.
- Permissions proposées.
- Niveau de confiance.
- Sources.
- Explication de la recommandation.

Actions :

- Approve.
- Edit and approve.
- Reject.
- Keep read-only.

Permettre la validation groupée des métadonnées descriptives sans autoriser en masse des commandes sensibles.

## 11.9. Interface de diagnostic

Lorsqu'un service tombe en panne, afficher clairement :

- Ce qui ne fonctionne pas.
- Depuis quand.
- Pourquoi, si la cause est connue.
- Le dernier message d'erreur.
- Les services impactés.
- Les tentatives de récupération.
- Les actions possibles.

Proposer un bouton « Diagnose » et, si autorisé, « Restart ».

Afficher la progression des actions sous une forme step-by-step.

L'utilisateur doit toujours comprendre ce qui est en cours, ce qui a réussi et ce qui bloque.

## 11.10. Settings

Sections :

- General.
- Discovery.
- AI Configuration.
- Health Monitoring.
- API & MCP.
- Security.
- Storage & Retention.

Inclure notamment :

- Configuration des dossiers de projets.
- Intervalle de scan.
- Configuration LM Studio.
- Sélection du modèle IA.
- Langue des descriptions.
- Règles d'exclusion.
- Gestion des tokens.
- Paramètres d'audit.
- Politique de rétention.
- Paramètres de notifications.

---

# LOT 12 — Logs, historique et audit

## 12.1. Logs applicatifs

Permettre, lorsque les sources sont disponibles :

- Consultation des dernières lignes.
- Recherche.
- Filtrage par niveau.
- Filtrage temporel.
- Suivi live.
- Export.
- Distinction stdout/stderr.

Ne pas prétendre pouvoir récupérer les logs d'un processus externe si aucune source de logs n'est accessible.

Pour les services lancés par Studio Control, prévoir une capture et rotation des logs.

## 12.2. Audit trail

Journaliser toutes les opérations modificatrices :

- Date et heure.
- Acteur.
- Origine : UI, API, MCP ou auto-recovery.
- Identité de l'intégration.
- Service concerné.
- Action demandée.
- Permission évaluée.
- Résultat.
- Durée.
- État avant et après.
- Erreur éventuelle.
- ID de corrélation.

Afficher les opérations refusées et leurs motifs.

Exemples :

- Julien a validé AutoStudio Worker.
- Hermes a redémarré PrimeStrider API.
- Auto-recovery a relancé un service après un crash.
- Hermes a tenté de décharger un modèle protégé : refusé.

## 12.3. Notifications

Prévoir un mécanisme d'événements persistants :

- Service crashed.
- Service recovered.
- Health degraded.
- Operation failed.
- Memory pressure critical.
- AI analysis completed.
- Manual review required.

Afficher les notifications dans l'interface.

Permettre aux agents de consulter les événements via l'API ou le MCP.

Préparer de futures notifications vers Althea ou Hermes sans imposer leur intégration active dans cette V2.

---

# LOT 13 — Persistance et performances

Conserver le moteur de stockage existant s'il répond aux besoins.

Si SQLite est déjà utilisé, le conserver et vérifier notamment :

- WAL si pertinent.
- Migrations versionnées.
- Index.
- Transactions.
- Contraintes d'intégrité.
- Gestion de la concurrence.
- Sauvegardes avant migration.

Entités indicatives :

- Projects.
- Services.
- Process observations.
- Endpoints.
- Dependencies.
- Service configurations.
- Permission policies.
- Discovery roots.
- AI analyses.
- AI suggestions.
- Approval records.
- Operations.
- Health checks.
- Incidents.
- Audit events.
- API credentials.
- Metric samples.

Ne pas créer inutilement une table séparée pour chaque concept si l'architecture existante permet une représentation simple et maintenable.

Les scans doivent être incrémentaux lorsque possible.

Les historiques de métriques et de logs doivent avoir une rétention configurable.

Les opérations longues, scans documentaires et analyses IA ne doivent pas bloquer le serveur web.

Préférer une file locale persistante et légère plutôt qu'introduire Redis, Celery ou une infrastructure distribuée sans nécessité.

Éviter les dépendances lourdes.

---

# LOT 14 — Tests, documentation et livraison

## Tests unitaires et intégration

Couvrir au minimum :

- Identité persistante des services.
- Rapprochement des processus.
- Déduplication.
- Parsing documentaire.
- Exclusion des secrets.
- Validation des résultats IA.
- Protection contre les instructions contenues dans les README.
- Gestion des métadonnées manuelles.
- Classification des services.
- Permissions.
- Authentification API.
- Autorisation MCP.
- Start/Stop/Restart.
- Idempotence.
- Changements de PID.
- Dépendances.
- Health checks.
- Auto-restart.
- Circuit breaker.
- Audit.
- Mode dégradé sans LM Studio.
- Mode dégradé sans Docker.
- Migrations depuis la V1.

Utiliser des fixtures, mocks et services de test isolés.

Ne jamais arrêter Hermes, AutoStudio, LM Studio, Althea ou d'autres services réels pendant les tests automatisés.

## Tests de sécurité

Vérifier notamment :

- Un token de lecture ne peut pas arrêter un service.
- Un agent ne peut pas modifier ses droits.
- Un processus système ne peut pas être arrêté via MCP.
- Une commande non validée ne peut pas être exécutée.
- Un PID réutilisé ne cible pas le mauvais processus.
- Une documentation malveillante ne provoque aucune action.
- Les secrets ne sont pas retournés dans les logs ou réponses API.
- Une requête provenant d'une page web non autorisée ne déclenche pas d'action.
- Studio Control ne peut pas être arrêté accidentellement par Hermes.

## Tests UI

Tester les workflows complets :

1. Découverte d'un projet.
2. Analyse IA.
3. Affichage du nom et de la description.
4. Validation de ses permissions.
5. Validation de sa configuration de lancement.
6. Start/Stop/Restart.
7. Simulation de panne.
8. Diagnostic.
9. Auto-restart.
10. Consultation du journal.
11. Contrôle via API et MCP.
12. Chargement et déchargement contrôlé d'un modèle LM Studio lorsque supporté.

## Documentation à produire ou mettre à jour

- `README.md`
- `docs/architecture.md`
- `docs/service-management.md`
- `docs/ai-discovery.md`
- `docs/security.md`
- `docs/api.md`
- `docs/mcp.md`
- `docs/hermes-integration.md`
- `docs/lm-studio.md`
- `docs/operations.md`
- `docs/migration-v1-v2.md`

Adapter les chemins à la structure documentaire actuelle.

---

# 15. Critères d'acceptation globaux

La V2 est considérée comme réussie lorsque :

- Les fonctionnalités opérationnelles de la V1 restent disponibles.
- Les processus génériques sont remplacés autant que possible par des noms de services compréhensibles.
- Les projets et leurs sous-services sont regroupés correctement.
- Les descriptions sont générées automatiquement à partir de la documentation locale.
- Les projets arrêtés peuvent être découverts.
- Les analyses IA ne sont pas répétées inutilement.
- Les modifications humaines ne sont pas écrasées.
- Les commandes de démarrage sont proposées et validées humainement.
- Les permissions sont explicites, persistantes et révocables.
- Hermes peut découvrir et administrer les services autorisés via MCP.
- Les processus système restent protégés.
- Les erreurs sont compréhensibles et les opérations traçables.
- Les health checks permettent de distinguer disponibilité réelle et présence d'un processus.
- L'auto-restart est configurable et ne crée pas de boucle infinie.
- LM Studio est administrable dans les limites de ses interfaces officielles.
- L'application reste utilisable lorsque Docker ou LM Studio sont indisponibles.
- L'API et MCP restent exclusivement accessibles localement.
- L'interface est significativement plus lisible et intuitive que celle de la V1.
- Aucune régression majeure n'est introduite.
- L'installation et le lancement restent simples et natifs sur macOS.

---

# 16. Méthode de réalisation

Commencer uniquement par une phase d'audit et de planification.

Produire :

1. État de l'architecture actuelle.
2. Inventaire des fonctionnalités V1.
3. Écarts entre la V1 et les objectifs V2.
4. Éléments à conserver.
5. Éléments à refactoriser.
6. Architecture cible.
7. Modèle de données cible.
8. Stratégie de migration.
9. Stratégie de sécurité.
10. Roadmap ordonnée par lots.
11. Dépendances entre les lots.
12. Critères précis de recette.
13. Risques et limitations identifiés.

Proposer un découpage réaliste en lots indépendamment testables. Regrouper les lots du cahier des charges lorsque cela simplifie l'implémentation.

Attendre ma validation du plan avant de modifier le code.

Après validation :

- Implémenter lot par lot.
- Ajouter les tests au fur et à mesure.
- Vérifier les fonctionnalités existantes.
- Documenter les décisions techniques.
- Produire des commits cohérents.
- Mettre à jour la documentation.
- Présenter après chaque lot les fonctionnalités livrées, les tests, les limitations et les étapes restantes.

Ne pas créer de fonctionnalités factices, de boutons sans action réelle ou d'indicateurs de statut simulés.

Le résultat final doit être un control plane local réellement opérationnel pour l'administration humaine et agentique du Mac Studio.