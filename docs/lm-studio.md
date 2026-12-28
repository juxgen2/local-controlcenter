# LM Studio

Studio Control utilise uniquement l’API locale.

- Statut : `GET /api/v1/models` puis fallback `/v1/models`
- Analyse : `POST /v1/chat/completions`
- Load/unload : `POST /api/v1/models/load` et `/unload` lorsque l’API installée les expose

Si LM Studio est arrêté, Studio Control continue. Les tests automatisés ne déchargent aucun modèle réel.
