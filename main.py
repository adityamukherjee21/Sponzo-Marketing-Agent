"""CLI entrypoint for generating Sponzo marketing draft packages."""

import argparse

from agents.orchestrator import SponzoGrowthOrchestrator
from config import Settings, ensure_runtime_dirs, validate_required_api_keys
from utils.api_healthcheck import run_api_healthcheck
from utils.logging_utils import configure_logging


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate Sponzo social content drafts")
    parser.add_argument("--topic", required=False, help="Main topic or campaign angle")
    parser.add_argument(
        "--platform",
        choices=["linkedin", "instagram"],
        required=False,
        help="Target platform",
    )
    parser.add_argument(
        "--audience",
        default=None,
        help="Override default audience from .env",
    )
    parser.add_argument(
        "--goal",
        default=None,
        help="Override default goal from .env",
    )
    parser.add_argument(
        "--generate-image",
        action="store_true",
        help="Call Gemini to generate an image asset",
    )
    parser.add_argument(
        "--healthcheck",
        action="store_true",
        help="Run fast Ollama/local-image connectivity checks and exit",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    settings = Settings.from_env()
    ensure_runtime_dirs(settings)
    logger = configure_logging(settings.logs_dir, settings.log_level)

    if args.healthcheck:
        success = run_api_healthcheck(settings, logger)
        raise SystemExit(0 if success else 1)

    if not args.topic or not args.platform:
        logger.error("--topic and --platform are required unless --healthcheck is used")
        raise SystemExit(2)

    try:
        validate_required_api_keys(settings, needs_image=args.generate_image)
    except ValueError as exc:
        logger.error("Configuration error: %s", exc)
        raise SystemExit(2) from exc

    try:
        orchestrator = SponzoGrowthOrchestrator(settings=settings, logger=logger)
        package = orchestrator.generate_draft_package(
            topic=args.topic,
            platform=args.platform,
            audience=args.audience or settings.default_audience,
            goal=args.goal or settings.default_goal,
            generate_image=args.generate_image,
        )
    except Exception as exc:
        logger.exception("Draft generation failed: %s", exc)
        raise SystemExit(1) from exc

    logger.info("Created draft package: %s", package.package_id)
    logger.info("Pending metadata: %s", package.pending_metadata_path)
    logger.info("Caption markdown: %s", package.caption_markdown_path)
    if package.image_path:
        logger.info("Image path: %s", package.image_path)
    else:
        logger.info("Image path: none")


if __name__ == "__main__":
    main()
