# Sécurité

- Bind localhost uniquement. Host hors loopback refusé.
- UI locale : CSRF Origin/Referer.
- Humain local : accès UI. Session admin prévue via `data/admin.secret`.
- Agents : tokens hashés, scopes `read`/`write`, jamais `admin`.
- Permissions évaluées côté backend pour UI, V1, Docker, REST et MCP.
- Commande V1 validée : utilisable par l’humain. Agents refusés tant que `agent_policy != allow`.
- Arrêt : PID géré + `create_time`, empreinte, cwd réel.
- Collecte documentaire : racines, `realpath`, symlinks sortants refusés, taille max, denylist secrets.
- Les README sont des données, jamais des instructions.
