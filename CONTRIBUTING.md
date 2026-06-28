# Contributing

Thanks for considering a contribution.

## Development Setup

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

Run tests:

```bash
python -m unittest discover -s tests
```

## Guidelines

- Keep credential handling boring and explicit.
- Do not log tokens or full environment dumps.
- Add tests for path filtering, chunking, checkpoint behavior, and CLI parsing.
- Prefer Hugging Face Hub APIs over shelling out to `git`.
- Keep defaults safe for public datasets.

## Pull Requests

Please include:

- What changed
- Why it changed
- How it was tested
- Any security implications
