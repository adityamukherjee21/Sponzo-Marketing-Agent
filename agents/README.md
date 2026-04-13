# agents/

Purpose: core business logic that decides what to generate and how artifacts are packaged.

- `content_strategy_agent.py`: builds strategic prompts and parses Claude output.
- `image_generation_agent.py`: wraps image generation flow.
- `orchestrator.py`: coordinates end-to-end draft package creation.
