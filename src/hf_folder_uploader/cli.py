from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Sequence

from hf_folder_uploader.uploader import UploadConfig, parse_size, upload_batch, upload_large_folder


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hf-folder-upload",
        description="Upload local folders to the Hugging Face Hub with large-folder or checkpointed batch mode.",
    )
    parser.add_argument("folder_path", type=Path, help="local folder to upload")
    parser.add_argument("--repo-id", required=True, help="target repo, e.g. username/my-dataset")
    parser.add_argument("--repo-type", default="dataset", choices=["dataset", "model", "space"])
    parser.add_argument("--strategy", default="large-folder", choices=["large-folder", "batch"])
    parser.add_argument("--token", default=os.environ.get("HF_TOKEN") or os.environ.get("HUGGINGFACE_HUB_TOKEN"))
    parser.add_argument("--revision", help="branch, tag, or PR ref to upload to")
    parser.add_argument("--private", action="store_true", help="create the repo as private if it does not exist")
    parser.add_argument("--allow-patterns", nargs="*", help="glob patterns to include")
    parser.add_argument("--ignore-patterns", nargs="*", help="glob patterns to ignore")

    parser.add_argument("--num-workers", type=int, default=16, help="workers for upload_large_folder")

    parser.add_argument("--path-in-repo", help="remote subfolder; batch strategy only")
    parser.add_argument("--max-files-per-commit", type=int, default=50)
    parser.add_argument("--max-bytes-per-commit", type=parse_size, default=parse_size("2gb"))
    parser.add_argument("--commit-message-prefix", default="Upload folder batch")
    parser.add_argument("--state-file", type=Path, help="checkpoint file for batch strategy")
    parser.add_argument("--retries", type=int, default=5)
    parser.add_argument("--retry-sleep", type=float, default=10.0)
    parser.add_argument("--dry-run", action="store_true", help="show batch plan without uploading")
    return parser


def config_from_args(args: argparse.Namespace) -> UploadConfig:
    return UploadConfig(
        folder_path=args.folder_path.expanduser().resolve(),
        repo_id=args.repo_id,
        repo_type=args.repo_type,
        token=args.token,
        revision=args.revision,
        private=args.private,
        allow_patterns=args.allow_patterns,
        ignore_patterns=args.ignore_patterns,
        num_workers=args.num_workers,
        path_in_repo=args.path_in_repo,
        max_files_per_commit=args.max_files_per_commit,
        max_bytes_per_commit=args.max_bytes_per_commit,
        commit_message_prefix=args.commit_message_prefix,
        state_file=args.state_file,
        retries=args.retries,
        retry_sleep=args.retry_sleep,
        dry_run=args.dry_run,
    )


def main(argv: Sequence[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    config = config_from_args(args)

    if not config.folder_path.is_dir():
        raise SystemExit(f"Folder does not exist: {config.folder_path}")
    if args.strategy == "large-folder" and config.path_in_repo:
        raise SystemExit(
            "upload_large_folder does not support --path-in-repo. "
            "Use --strategy batch, or arrange the subfolder structure locally."
        )

    try:
        if args.strategy == "large-folder":
            upload_large_folder(config)
        else:
            upload_batch(config)
    except (RuntimeError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
