# hf-folder-uploader

`hf-folder-uploader` is a small Python utility for uploading large local folders
to the Hugging Face Hub.

It supports two upload strategies:

- `large-folder`: uses `HfApi.upload_large_folder()`, which is the recommended
  Hugging Face path for large folders.
- `batch`: uploads smaller commits with retry logic and a local checkpoint file
  so interrupted uploads can be resumed.

The package is useful for dataset, model, or Space assets that are too large or
too numerous for one comfortable upload.

## Install

From a local checkout:

```bash
python -m pip install .
```

For development:

```bash
python -m pip install -e .
```

Authenticate with Hugging Face using either:

```bash
huggingface-cli login
```

or:

```bash
export HF_TOKEN=hf_...
```

Use a token with the smallest scope needed for the target repository.

## Quick Start

Recommended large-folder mode:

```bash
hf-folder-upload /path/to/local/folder \
  --repo-id username/my-dataset \
  --repo-type dataset
```

Preview a checkpointed batch upload without sending files:

```bash
hf-folder-upload /path/to/local/folder \
  --repo-id username/my-dataset \
  --repo-type dataset \
  --strategy batch \
  --dry-run
```

Run a checkpointed batch upload:

```bash
hf-folder-upload /path/to/local/folder \
  --repo-id username/my-dataset \
  --repo-type dataset \
  --strategy batch \
  --max-files-per-commit 50 \
  --max-bytes-per-commit 2gb
```

Upload into a subfolder in the repo:

```bash
hf-folder-upload /path/to/local/folder \
  --repo-id username/my-dataset \
  --repo-type dataset \
  --strategy batch \
  --path-in-repo data/manifest
```

`--path-in-repo` is only supported by `batch` mode. Hugging Face
`upload_large_folder()` uploads the given folder as the root of the destination.

## Resume Behavior

Batch mode writes a checkpoint file:

```text
/path/to/local/folder/.hf_upload_state.json
```

If an upload is interrupted, rerun the same command. Completed chunks whose file
fingerprints still match will be skipped.

The checkpoint file does not store your Hugging Face token.

## Filtering Files

By default, common local-only and sensitive files are ignored, including:

- VCS metadata such as `.git/`
- Python caches
- `.env` and `.env.*`
- local upload checkpoint files
- `.DS_Store`

You can add custom filters:

```bash
hf-folder-upload ./dataset \
  --repo-id username/my-dataset \
  --allow-patterns "*.csv" "wavs/*.wav" \
  --ignore-patterns "tmp/**" "*.bak"
```

Pattern matching is applied to paths relative to the folder being uploaded.

## Examples

- [Tamil TTS dataset upload](docs/examples/tamil-tts-dataset.md): upload a
  46k-file, 11.9 GiB Hugging Face dataset, including how to recover from the
  Hub's 10,000-files-per-directory limit by staging a sharded layout.

## Python API

```python
from pathlib import Path

from hf_folder_uploader import UploadConfig, upload_batch, upload_large_folder

config = UploadConfig(
    folder_path=Path("data/manifest"),
    repo_id="username/my-dataset",
    repo_type="dataset",
)

upload_large_folder(config)
```

For checkpointed batch mode:

```python
from pathlib import Path

from hf_folder_uploader import UploadConfig, upload_batch

config = UploadConfig(
    folder_path=Path("data/manifest"),
    repo_id="username/my-dataset",
    repo_type="dataset",
    max_files_per_commit=50,
    max_bytes_per_commit=2 * 1024**3,
)

upload_batch(config)
```

## Security Posture

This project is intentionally conservative about credentials and local files:

- It reads tokens from `--token`, `HF_TOKEN`, `HUGGINGFACE_HUB_TOKEN`, or the
  normal Hugging Face credential store.
- It does not log tokens.
- It does not write tokens to the resume checkpoint.
- It ignores `.env` files by default.
- It supports `--dry-run` so you can inspect batch boundaries before upload.
- It supports `--allow-patterns` and `--ignore-patterns` so you can constrain the
  exact upload surface.
- It creates repositories with `exist_ok=True`, avoiding destructive repo
  operations.

Before uploading to a public repository, run:

```bash
hf-folder-upload /path/to/folder \
  --repo-id username/my-dataset \
  --strategy batch \
  --dry-run
```

Then inspect the folder for secrets, licenses, private data, and regulated data.
This tool cannot determine whether a dataset is legally or ethically safe to
publish.

## Release Checklist

1. Replace `YOUR_USERNAME` in `pyproject.toml`.
2. Run tests:

   ```bash
   python -m unittest discover -s tests
   ```

3. Build the package:

   ```bash
   python -m pip install build
   python -m build
   ```

4. Publish the Git repository to GitHub.
5. Optionally publish the Python package to PyPI.

## License

MIT
