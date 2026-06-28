# Example: Tamil TTS Dataset Upload

This example documents a real upload of a prepared Tamil text-to-speech dataset
folder to the Hugging Face Hub.

Target:

```text
asishbala/tamil-tts-dataset
```

Local source folder:

```text
/Users/asishbalakrishnan/code/voice-training/tamil-tts/data/manifest
```

The source folder contained:

- `train.csv`
- `val.csv`
- `test.csv`
- `wavs/<speaker>/<clip>.wav`

Dry-run planning showed:

```text
Found 46371 files in 928 chunks (11.05 GiB).
```

The on-disk folder size was:

```text
28G /Users/asishbalakrishnan/code/voice-training/tamil-tts/data/manifest
```

The Hugging Face upload client reported the transfer size as about `11.9G`.

## Authentication

The environment did not initially have `huggingface_hub` installed, so the
uploader repo used a local virtual environment:

```bash
cd /Users/asishbalakrishnan/code/hf-folder-uploader
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e .
```

Authentication was available through the Hugging Face credential store:

```bash
.venv/bin/python - <<'PY'
from huggingface_hub import HfApi

print(HfApi().whoami()["name"])
PY
```

Output:

```text
asishbala
```

## Initial Upload Attempt

The first attempt used the recommended large-folder strategy:

```bash
.venv/bin/python -m hf_folder_uploader \
  /Users/asishbalakrishnan/code/voice-training/tamil-tts/data/manifest \
  --repo-id asishbala/tamil-tts-dataset \
  --repo-type dataset \
  --strategy large-folder \
  --num-workers 16
```

The upload client warned that one directory exceeded Hugging Face's recommended
directory size:

```text
Folder 'wavs/b85e0c9ae3d43b73' contains 12,062 entries.
This exceeds the recommended 10,000 entries per folder.
```

Later, the Hub rejected the commit because the repository would have violated
the hard per-directory limit:

```text
Your push was rejected because it contains too many files per directory.
Each directory in your git repo can only contain up to 10000 files.
Offending directories: /wavs/b85e0c9ae3d43b73/
```

The upload was stopped. The partial remote repository contained `17,401` files,
so it was deleted and recreated before retrying with a corrected layout.

## Create a Hub-Safe Staging Folder

The fix was to stage a sharded folder layout:

```text
wavs/<speaker>/<file-prefix>/<clip>.wav
```

For example:

```text
wavs/0a523c4426f23fb7/00/000928.wav
```

The staging process used hardlinks for WAV files, so the local filesystem did
not need to duplicate the full audio payload.

```bash
.venv/bin/python - <<'PY'
from __future__ import annotations

import csv
import os
import shutil
from pathlib import Path

src = Path("/Users/asishbalakrishnan/code/voice-training/tamil-tts/data/manifest")
dst = Path("/Users/asishbalakrishnan/code/voice-training/tamil-tts/data/manifest_hf_upload")

if dst.exists():
    shutil.rmtree(dst)
(dst / "wavs").mkdir(parents=True)

path_map: dict[str, str] = {}
linked = 0
for wav in sorted((src / "wavs").glob("*/*.wav")):
    speaker = wav.parent.name
    shard = wav.stem[:2]
    rel_old = wav.relative_to(src).as_posix()
    rel_new = f"wavs/{speaker}/{shard}/{wav.name}"
    out = dst / rel_new
    out.parent.mkdir(parents=True, exist_ok=True)
    os.link(wav, out)
    path_map[rel_old] = rel_new
    linked += 1

for csv_name in ("train.csv", "val.csv", "test.csv"):
    with (src / csv_name).open("r", encoding="utf-8", newline="") as f_in, (
        dst / csv_name
    ).open("w", encoding="utf-8", newline="") as f_out:
        reader = csv.reader(f_in, delimiter="|")
        writer = csv.writer(f_out, delimiter="|")
        header = next(reader)
        writer.writerow(header)
        rel_idx = header.index("rel_path")
        for row in reader:
            row[rel_idx] = path_map.get(row[rel_idx], row[rel_idx])
            writer.writerow(row)

(dst / "README.md").write_text(
    """---
license: cc0-1.0
task_categories:
- text-to-speech
language:
- ta
pretty_name: Tamil TTS Manifest
---

# Tamil TTS Manifest

Prepared training manifest and WAV files for Tamil text-to-speech experiments.

The CSV files use pipe-delimited columns: `rel_path`, `text`, `phonemes`,
`speaker`. WAV files are sharded under `wavs/<speaker>/<prefix>/` to stay within
Hugging Face Hub directory limits.
""",
    encoding="utf-8",
)

print(f"Linked {linked} wav files")
print(f"Wrote staged folder: {dst}")
PY
```

Output:

```text
Linked 46368 wav files
Wrote staged folder: /Users/asishbalakrishnan/code/voice-training/tamil-tts/data/manifest_hf_upload
```

## Validate the Staged Folder

Before retrying the upload, verify that every CSV path resolves and no directory
is over the Hub limit.

```bash
.venv/bin/python - <<'PY'
from pathlib import Path
import csv

root = Path("/Users/asishbalakrishnan/code/voice-training/tamil-tts/data/manifest_hf_upload")
missing = []
rows = 0

for csv_name in ("train.csv", "val.csv", "test.csv"):
    with (root / csv_name).open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="|")
        for row in reader:
            rows += 1
            if not (root / row["rel_path"]).is_file():
                missing.append(row["rel_path"])
                if len(missing) >= 10:
                    break
    if missing:
        break

print(f"rows={rows}")
print(f"missing={len(missing)}")
if missing:
    print("\n".join(missing))
PY
```

Expected output:

```text
rows=46368
missing=0
```

Check directory fanout:

```bash
find /Users/asishbalakrishnan/code/voice-training/tamil-tts/data/manifest_hf_upload \
  -type d -print0 |
while IFS= read -r -d '' d; do
  c=$(find "$d" -maxdepth 1 -type f | wc -l | tr -d ' ')
  if [ "$c" -gt 9000 ]; then
    printf '%s %s\n' "$c" "$d"
  fi
done | sort -nr
```

Expected output: no lines.

## Clean Up the Partial Remote Repository

Because the first attempt had already committed some flat-layout paths, the
remote dataset repo was deleted and recreated before the clean upload.

Only do this when the remote repository contains failed or disposable upload
state.

```bash
.venv/bin/python - <<'PY'
from huggingface_hub import HfApi

api = HfApi()
repo_id = "asishbala/tamil-tts-dataset"

api.delete_repo(repo_id=repo_id, repo_type="dataset")
api.create_repo(repo_id=repo_id, repo_type="dataset", exist_ok=True, private=False)
PY
```

## Upload the Sharded Folder

```bash
.venv/bin/python -m hf_folder_uploader \
  /Users/asishbalakrishnan/code/voice-training/tamil-tts/data/manifest_hf_upload \
  --repo-id asishbala/tamil-tts-dataset \
  --repo-type dataset \
  --strategy large-folder \
  --num-workers 16
```

Progress checkpoints from the successful run:

```text
Files: hashed 46372/46372 (11.9G/11.9G)
pre-uploaded: 46369/46369 (11.9G/11.9G)
committed: 5800/46372 (1.4G/11.9G)
committed: 12800/46372 (3.0G/11.9G)
committed: 25800/46372 (6.4G/11.9G)
committed: 42800/46372 (10.9G/11.9G)
```

The command exited with status `0`.

## Verify the Remote Dataset

```bash
.venv/bin/python - <<'PY'
from huggingface_hub import HfApi

api = HfApi()
files = api.list_repo_files(
    repo_id="asishbala/tamil-tts-dataset",
    repo_type="dataset",
)

print(f"files={len(files)}")
for name in ["README.md", "train.csv", "val.csv", "test.csv"]:
    print(f"{name}={name in files}")

print("sample_wavs=")
for path in files:
    if path.startswith("wavs/"):
        print(path)
        break

flat = [path for path in files if path.startswith("wavs/") and len(path.split("/")) == 3]
print(f"flat_wav_paths={len(flat)}")
PY
```

Observed output:

```text
files=46373
README.md=True
train.csv=True
val.csv=True
test.csv=True
sample_wavs=
wavs/0a523c4426f23fb7/00/000928.wav
flat_wav_paths=0
```

The dataset was available at:

```text
https://huggingface.co/datasets/asishbala/tamil-tts-dataset
```

## Lessons

- `upload_large_folder()` can recover and continue through many large upload
  mechanics, but it cannot bypass Hugging Face repository limits.
- A folder can upload blobs successfully and still fail later during the commit
  phase if the repository layout violates Hub rules.
- Keep very large directories sharded before uploading. A simple prefix shard
  such as `<clip-id first two characters>` is often enough.
- For staging large local datasets on the same filesystem, hardlinks avoid
  copying the full payload.
- Always verify CSV manifests after rewriting paths.
- If a failed attempt partially committed an unusable layout, clean the remote
  repo before retrying so consumers do not see both layouts.
