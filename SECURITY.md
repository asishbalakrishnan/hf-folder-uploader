# Security Policy

## Supported Versions

Security fixes are provided for the latest released version.

## Reporting a Vulnerability

Please report suspected vulnerabilities privately before opening a public issue.

Until this repository is published, contact the maintainer directly. After
publication, add a private vulnerability reporting channel in the repository
settings and update this section with the preferred contact.

Include:

- A description of the issue
- Steps to reproduce
- Potential impact
- Affected version or commit
- Whether any credentials, private files, or private repositories were exposed

## Credential Handling

This project expects Hugging Face credentials to come from one of these sources:

- `--token`
- `HF_TOKEN`
- `HUGGINGFACE_HUB_TOKEN`
- The Hugging Face CLI credential store

The tool does not intentionally print tokens or write them to checkpoint files.
Do not pass tokens through shell history on shared machines. Prefer environment
variables or `huggingface-cli login`.

## Safe Upload Practices

Before uploading to a public Hugging Face repository:

1. Run with `--strategy batch --dry-run`.
2. Inspect the local folder for secrets, private data, regulated data, and files
   with unclear licenses.
3. Use `--allow-patterns` for the smallest intended upload surface.
4. Keep the target repository private until review is complete.
5. Use the least-privileged Hugging Face token that can complete the upload.
6. Rotate the token immediately if it appears in logs, shell history, or a
   published file.

The tool ignores common risky files such as `.env` and `.git/` by default, but
that is not a substitute for reviewing your dataset and metadata.
