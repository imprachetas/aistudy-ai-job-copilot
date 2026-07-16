# Quick Start — Docker

## Prerequisites
- Docker Desktop installed and running
- 4 GB RAM available

## Step 1 — Set up environment

```bash
cp .env.example .env
```

Open `.env` and fill in:
```
JWT_SECRET=     ← run: python -c "import secrets; print(secrets.token_hex(32))"
ENCRYPTION_KEY= ← run: python -c "import base64,os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

## Step 2 — Start everything

```bash
docker compose up --build
```

First run downloads ~2-3 GB of images. Takes 5-10 minutes.
Watch for: `api | Application startup complete`

## Step 3 — Pull the LLM model (one-time, ~9 GB)

```bash
docker exec -it copilot-ollama ollama pull qwen2.5:14b
```

**Skip this** if you're using a cloud LLM (OpenAI, Gemini, etc.)
Just set `LLM_MODEL=openai/gpt-4o` and `OPENAI_API_KEY=sk-...` in `.env`

## Step 4 — Open the app

| Service      | URL                                    |
|-------------|---------------------------------------|
| Web app     | http://localhost:3000                  |
| API docs    | http://localhost:8000/docs             |
| Qdrant UI   | http://localhost:6333/dashboard        |
| Neo4j UI    | http://localhost:7474 (neo4j/copilot_dev) |

## Useful commands

```bash
docker compose up -d          # run in background
docker compose logs -f api    # watch API logs
docker compose restart api    # restart after .env changes
docker compose down           # stop everything
docker compose down -v        # stop and delete all data
```
