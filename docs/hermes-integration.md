# Intégration Hermes

Ne pas modifier `~/.hermes/config.yaml` automatiquement.

1. Créer un jeton dans Settings → Jetons agents, scope `read` ou `write`.
2. Ajouter manuellement dans Hermes :

```yaml
mcp_servers:
  studio_control:
    url: http://127.0.0.1:8765/mcp
    headers:
      Authorization: Bearer <token>
    enabled: true
```

3. Tester avec `hermes mcp test studio_control`.

Les services migrés restent `agent_policy=deny` jusqu’à validation humaine dans la fiche service.

Limite : si Hermes dispose déjà d’un shell sous le même utilisateur macOS, le token ne l’isole pas. Il protège uniquement HTTP/MCP.
