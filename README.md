# Sponzo Brand Growth Agent (V1)

Production-grade starter architecture for generating high-engagement LinkedIn and Instagram marketing content for Sponzo.

## What This System Does

- Uses local Ollama for strategic content writing
- Uses local image adapter (with premium fallback renderer)
- Exports markdown captions, snapshots, and publishing-ready packages
- Stores drafts in a human review queue
- Provides a Streamlit dashboard for approve/reject flow
- Records topic feedback in memory for better future ideas
- Supports manual posting after approval

## V1 Stack

- Python
- Ollama (qwen2.5:7b)
- Local image adapter (FLUX/SD-ready)
- Streamlit dashboard
- JSON + Markdown file outputs

## Folder Structure

```text
sponzo-marketing-agent/
  agents/         # Business logic: strategy, image generation, orchestration
  integrations/   # External API clients (Claude + Gemini)
  dashboard/      # Streamlit app for human review and approval
  memory/         # Topic-performance memory and seed memory examples
  outputs/        # Generated draft packages and review state folders
  assets/         # Brand inputs, templates, and generated reusable assets
  logs/           # Rotating application logs
  utils/          # Shared helpers, data models, and utilities
  config.py       # Environment-driven settings and runtime paths
  main.py         # CLI entrypoint for draft generation
  requirements.txt
  .env.example
```

## Quick Start

1. Create and activate virtual environment.
2. Install dependencies.
3. Create `.env` from `.env.example`.
4. Start Ollama server.
5. Generate a draft.
6. Run dashboard and approve/reject.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
ollama serve
python main.py --topic "Creator trust playbook" --platform linkedin --generate-image
streamlit run dashboard/app.py
```

## CLI Usage

```bash
python main.py \
  --topic "Sponsor outreach framework" \
  --platform instagram \
  --audience "creators_and_sponsors" \
  --goal "platform_credibility_and_trust" \
  --generate-image
```

## Approval Workflow

1. New drafts are written to:
   - `outputs/markdown/`
  - `assets/generated/images/` (when generated)
   - `outputs/pending/` (metadata queue)
2. Dashboard reviewers approve or reject pending items.
3. Approved metadata moves to `outputs/approved/`.
4. Rejected metadata moves to `outputs/rejected/`.
5. Approval also creates a timestamped package in `outputs/publishing-ready/`.
6. Approved posts are then published manually on social platforms.

## Environment Variables

See `.env.example` for all variables. Required keys:

- `OLLAMA_BASE_URL`
- `OLLAMA_MODEL`
- `OLLAMA_TIMEOUT_SECONDS`
- `LOCAL_IMAGE_PROVIDER` and `LOCAL_IMAGE_ENDPOINT` (only when image provider is enabled)

## Stable Usage Routine

1. Start local model runtime: `ollama serve`
2. Verify health quickly: `python main.py --healthcheck`
3. Generate from dashboard `Generate` tab (or CLI as fallback)
4. Approve/reject from `Approval Queue`
5. Use `Saved` tab for approved content review

## Beginner-Friendly Architecture Notes

- Separation of concerns:
  - API calling lives in `integrations/`
  - Prompting/business logic lives in `agents/`
  - UI workflow lives in `dashboard/`
- Simple file-based persistence keeps V1 easy to operate and debug.
- Typed dataclasses in `utils/models.py` keep payloads explicit.
- Rotating logs prevent unbounded log growth.

## Production Upgrade Ideas (V2)

- Add retry/backoff and request timeouts for external APIs
- Add test suite with mocked API clients
- Add SQLite/Postgres state store for workflow history
- Add content policy and brand voice validation rules
- Add scheduled auto-generation and queue limits
- Add direct LinkedIn + Instagram publishing adapters with token refresh handling
