# Studio Control

Centre de contrôle local des services d'un Mac Studio (Apple Silicon) :
découverte automatique des processus et des ports TCP, supervision Docker,
registre persistant SQLite et contrôle Start / Stop / Restart — le tout en
**Python natif**, sans Docker, sans framework frontend.

## Démarrage rapide

```bash
./install.sh        # uv sync : crée .venv et installe les dépendances
./start.sh          # démarre en arrière-plan
# → http://127.0.0.1:8765
./stop.sh           # arrêt propre
```

Ou directement :

```bash
uv run python -m studio_control
```

## Fonctionnalités (V1)

- **Découverte** : scan des sockets TCP en écoute via psutil (par processus,
  fallback `lsof`), regroupement par PID, technologie détectée (Python,
  Node.js, Java…), CPU/RAM/uptime, services système masqués par défaut.
- **Docker** : conteneurs actifs/arrêtés via la CLI, regroupés par projet
  Compose ; actions start/stop/restart (aucune suppression). Fonctionne
  quand le daemon Docker est arrêté.
- **Registre SQLite** : les services détectés sont conservés (même arrêtés,
  même après redémarrage de Studio Control) ; ajout/édition manuel, favoris,
  catégories et tags. Une commande détectée n'est **jamais** exécutée sans
  validation explicite.
- **Contrôle natif** : SIGTERM puis SIGKILL, vérification d'identité du PID,
  protection de Studio Control lui-même, détection des conflits de ports,
  logs capturés dans `data/logs/`, plafonnés en taille.
- **IA locale** : configuration persistante de l’API LM Studio, modèle chargé
  et indicateur de disponibilité.
- **Interface** : dark mode, 5 sections (Overview, Services, Ports, Docker,
  IA locale), rafraîchissement toutes les 5 s, recherche, filtres, tri, panneau
  détail avec copie en un clic.

## Configuration

| Variable | Défaut | Effet |
|---|---|---|
| `STUDIO_CONTROL_PORT` | `8765` | Port d'écoute |
| `STUDIO_CONTROL_HOST` | `127.0.0.1` | Interface d'écoute (localhost uniquement) |
| `STUDIO_CONTROL_DATA_DIR` | `data` | Base SQLite, logs et PID |
| `STUDIO_CONTROL_SCAN_INTERVAL` | `5` | Intervalle de scan (secondes) |
| `STUDIO_CONTROL_LLM_ADDRESS` | `127.0.0.1:1234` | Adresse par défaut de l’API LM Studio |

## Démarrage à l'ouverture de session (optionnel)

```bash
./install_launchagent.sh            # installe le LaunchAgent
./install_launchagent.sh uninstall  # le retire
```

## Sécurité

- Écoute sur localhost uniquement, aucun `sudo`.
- Les actions de contrôle refusent les requêtes dont l'origine n'est pas
  locale (protection CSRF par en-tête `Origin`).
- Secrets masqués dans les commandes et les logs affichés.
- Verrou par service : pas d'actions simultanées contradictoires.

## Développement

```bash
uv sync --dev
uv run python -m pytest -q
```

Voir [PROGRESS.md](PROGRESS.md) pour l'état des lots.