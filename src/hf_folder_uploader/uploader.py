from __future__ import annotations

import fnmatch
import inspect
import json
import os
import posixpath
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence


DEFAULT_IGNORE_PATTERNS = (
    ".git/**",
    "**/.git/**",
    ".hg/**",
    "**/.hg/**",
    ".svn/**",
    "**/.svn/**",
    "__pycache__/**",
    "**/__pycache__/**",
    ".pytest_cache/**",
    "**/.pytest_cache/**",
    ".mypy_cache/**",
    "**/.mypy_cache/**",
    ".ruff_cache/**",
    "**/.ruff_cache/**",
    ".DS_Store",
    "**/.DS_Store",
    ".env",
    ".env.*",
    "**/.env",
    "**/.env.*",
    ".hf_upload_state*.json",
    "**/.hf_upload_state*.json",
)


@dataclass(frozen=True)
class LocalFile:
    """A local file selected for upload."""

    local_path: Path
    rel_path: str
    size: int
    mtime_ns: int

    def fingerprint(self) -> dict[str, int | str]:
        return {
            "path": self.rel_path,
            "size": self.size,
            "mtime_ns": self.mtime_ns,
        }


@dataclass(frozen=True)
class UploadConfig:
    """Configuration for a Hugging Face folder upload."""

    folder_path: Path
    repo_id: str
    repo_type: str = "dataset"
    token: str | None = None
    revision: str | None = None
    private: bool = False
    allow_patterns: Sequence[str] | None = None
    ignore_patterns: Sequence[str] | None = None
    num_workers: int = 16
    path_in_repo: str | None = None
    max_files_per_commit: int = 50
    max_bytes_per_commit: int = 2 * 1024**3
    commit_message_prefix: str = "Upload folder batch"
    state_file: Path | None = None
    retries: int = 5
    retry_sleep: float = 10.0
    dry_run: bool = False
    output: object = field(default=sys.stdout, compare=False)
    error_output: object = field(default=sys.stderr, compare=False)


def _as_patterns(values: Sequence[str] | None) -> tuple[str, ...]:
    return tuple(v for v in (values or ()) if v)


def _matches_any(path: str, patterns: Sequence[str]) -> bool:
    return any(fnmatch.fnmatch(path, pattern) for pattern in patterns)


def repo_path(rel_path: str, path_in_repo: str | None) -> str:
    rel_path = rel_path.replace(os.sep, "/")
    if not path_in_repo:
        return rel_path
    return posixpath.join(path_in_repo.strip("/"), rel_path)


def iter_files(
    folder_path: Path,
    allow_patterns: Sequence[str] | None = None,
    ignore_patterns: Sequence[str] | None = None,
) -> list[LocalFile]:
    """Return uploadable files under ``folder_path`` in deterministic order."""

    folder_path = folder_path.expanduser().resolve()
    allow_patterns = _as_patterns(allow_patterns)
    combined_ignore_patterns = DEFAULT_IGNORE_PATTERNS + _as_patterns(ignore_patterns)

    files: list[LocalFile] = []
    for path in sorted(folder_path.rglob("*")):
        if not path.is_file():
            continue
        rel_path = path.relative_to(folder_path).as_posix()
        if allow_patterns and not _matches_any(rel_path, allow_patterns):
            continue
        if _matches_any(rel_path, combined_ignore_patterns):
            continue
        stat = path.stat()
        files.append(
            LocalFile(
                local_path=path,
                rel_path=rel_path,
                size=stat.st_size,
                mtime_ns=stat.st_mtime_ns,
            )
        )
    return files


def chunk_files(
    files: Iterable[LocalFile],
    max_files_per_commit: int,
    max_bytes_per_commit: int,
) -> list[list[LocalFile]]:
    """Split files into upload chunks constrained by count and total bytes."""

    if max_files_per_commit < 1:
        raise ValueError("max_files_per_commit must be at least 1")
    if max_bytes_per_commit < 1:
        raise ValueError("max_bytes_per_commit must be at least 1")

    chunks: list[list[LocalFile]] = []
    current: list[LocalFile] = []
    current_bytes = 0

    for file in files:
        oversized = current and current_bytes + file.size > max_bytes_per_commit
        too_many = current and len(current) >= max_files_per_commit
        if oversized or too_many:
            chunks.append(current)
            current = []
            current_bytes = 0

        current.append(file)
        current_bytes += file.size

    if current:
        chunks.append(current)
    return chunks


def load_state(state_path: Path) -> dict:
    if not state_path.exists():
        return {"completed_chunks": {}}
    with state_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_state(state_path: Path, state: dict) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_path.with_suffix(state_path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, sort_keys=True)
        f.write("\n")
    tmp_path.replace(state_path)


def chunk_fingerprint(chunk: Sequence[LocalFile]) -> list[dict[str, int | str]]:
    return [file.fingerprint() for file in chunk]


def retry_sleep(attempt: int, base_seconds: float) -> None:
    time.sleep(min(base_seconds * (2 ** (attempt - 1)), 60.0))


def upload_large_folder(config: UploadConfig) -> None:
    """Upload with ``HfApi.upload_large_folder``."""

    try:
        from huggingface_hub import HfApi
    except ImportError as exc:
        raise RuntimeError("Install the package with the huggingface_hub dependency first.") from exc

    api = HfApi(token=config.token)
    kwargs = {
        "repo_id": config.repo_id,
        "repo_type": config.repo_type,
        "folder_path": str(config.folder_path),
        "revision": config.revision,
        "private": config.private,
        "token": config.token,
        "num_workers": config.num_workers,
        "allow_patterns": config.allow_patterns,
        "ignore_patterns": config.ignore_patterns,
    }
    signature = inspect.signature(api.upload_large_folder)
    supported_kwargs = {key: value for key, value in kwargs.items() if key in signature.parameters and value is not None}
    api.upload_large_folder(**supported_kwargs)


def upload_batch(config: UploadConfig) -> None:
    """Upload a folder as smaller commits with a local resume checkpoint."""

    files = iter_files(config.folder_path, config.allow_patterns, config.ignore_patterns)
    if not files:
        raise ValueError(f"No uploadable files found under {config.folder_path}")

    chunks = chunk_files(files, config.max_files_per_commit, config.max_bytes_per_commit)
    total_size = sum(file.size for file in files)
    print(
        f"Found {len(files)} files in {len(chunks)} chunks ({total_size / (1024 ** 3):.2f} GiB).",
        file=config.output,
    )

    if config.dry_run:
        for index, chunk in enumerate(chunks, start=1):
            chunk_size = sum(file.size for file in chunk)
            print(
                f"chunk {index:04d}: {len(chunk)} files, {chunk_size / (1024 ** 2):.1f} MiB",
                file=config.output,
            )
        return

    try:
        from huggingface_hub import CommitOperationAdd, HfApi
    except ImportError as exc:
        raise RuntimeError("Install the package with the huggingface_hub dependency first.") from exc

    api = HfApi(token=config.token)
    api.create_repo(
        repo_id=config.repo_id,
        repo_type=config.repo_type,
        private=config.private,
        exist_ok=True,
        token=config.token,
    )

    state_path = config.state_file or config.folder_path / ".hf_upload_state.json"
    state = load_state(state_path)
    state.update(
        {
            "repo_id": config.repo_id,
            "repo_type": config.repo_type,
            "revision": config.revision,
            "path_in_repo": config.path_in_repo,
        }
    )

    completed = state.setdefault("completed_chunks", {})
    for index, chunk in enumerate(chunks, start=1):
        key = f"{index:04d}"
        fingerprint = chunk_fingerprint(chunk)
        if completed.get(key, {}).get("files") == fingerprint:
            print(f"[{index}/{len(chunks)}] skipping completed chunk", file=config.output)
            continue

        operations = [
            CommitOperationAdd(
                path_in_repo=repo_path(file.rel_path, config.path_in_repo),
                path_or_fileobj=str(file.local_path),
            )
            for file in chunk
        ]
        message = f"{config.commit_message_prefix} {index}/{len(chunks)}"
        print(f"[{index}/{len(chunks)}] uploading {len(chunk)} files ...", file=config.output)

        for attempt in range(1, config.retries + 1):
            try:
                api.create_commit(
                    repo_id=config.repo_id,
                    repo_type=config.repo_type,
                    revision=config.revision,
                    operations=operations,
                    commit_message=message,
                    token=config.token,
                )
                completed[key] = {"files": fingerprint}
                save_state(state_path, state)
                break
            except Exception as exc:
                if attempt >= config.retries:
                    raise
                print(
                    f"  attempt {attempt}/{config.retries} failed: {exc!r}; retrying ...",
                    file=config.error_output,
                )
                retry_sleep(attempt, config.retry_sleep)

    print(f"Upload complete. Checkpoint: {state_path}", file=config.output)


def parse_size(value: str) -> int:
    """Parse byte sizes such as ``500mb``, ``2gb``, or raw bytes."""

    text = value.strip().lower()
    multipliers = {
        "b": 1,
        "kb": 1024,
        "mb": 1024**2,
        "gb": 1024**3,
        "tb": 1024**4,
    }
    for suffix, multiplier in sorted(multipliers.items(), key=lambda item: len(item[0]), reverse=True):
        if text.endswith(suffix):
            return int(float(text[: -len(suffix)]) * multiplier)
    return int(text)
