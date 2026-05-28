from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.analysis.pipeline import run_pipeline
from backend.config import DEFAULT_KEYWORDS, DEFAULT_PROFILE, DEFAULT_SLEEP_MAX, DEFAULT_SLEEP_MIN


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the opinion analysis platform pipeline.")
    parser.add_argument("--profile-slug", default=DEFAULT_PROFILE.slug)
    parser.add_argument("--profile-title", default=DEFAULT_PROFILE.title)
    parser.add_argument("--description", default=DEFAULT_PROFILE.description)
    parser.add_argument(
        "--keywords",
        nargs="+",
        default=list(DEFAULT_KEYWORDS),
        help="Keywords to analyze. Defaults to the platform default profile.",
    )
    parser.add_argument("--max-posts", type=int, default=8)
    parser.add_argument("--max-comments", type=int, default=3)
    parser.add_argument("--sleep-min", type=float, default=DEFAULT_SLEEP_MIN)
    parser.add_argument("--sleep-max", type=float, default=DEFAULT_SLEEP_MAX)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    report = run_pipeline(
        profile_slug=args.profile_slug,
        profile_title=args.profile_title,
        description=args.description,
        keywords=args.keywords,
        source="remote",
        max_posts=args.max_posts,
        max_comments=args.max_comments,
        sleep_min=args.sleep_min,
        sleep_max=args.sleep_max,
    )
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
