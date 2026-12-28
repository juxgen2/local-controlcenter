# Migration V1 → V2

Point de restauration Git : `ae29654` sur `main`.

Au premier démarrage V2 :

1. Backup SQLite via `Connection.backup()` dans `data/backups/`.
2. Application des migrations 1 et 2.
3. Conservation de `services.id` et `services.key`.
4. Création de projets à partir du cwd / Compose.
5. `agent_policy=deny` et `management_level=read_only` par défaut.

Restauration :

1. Arrêter Studio Control.
2. Remplacer `data/studio-control.db` par une sauvegarde de `data/backups/`.
3. Relancer.

Les tests de migration utilisent une copie ou une fixture, jamais la base de production.
