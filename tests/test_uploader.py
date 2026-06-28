from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hf_folder_uploader.uploader import chunk_files, iter_files, parse_size, repo_path


class UploaderTests(unittest.TestCase):
    def test_parse_size(self) -> None:
        self.assertEqual(parse_size("42"), 42)
        self.assertEqual(parse_size("2kb"), 2048)
        self.assertEqual(parse_size("1.5mb"), int(1.5 * 1024**2))

    def test_repo_path(self) -> None:
        self.assertEqual(repo_path("a/b.txt", None), "a/b.txt")
        self.assertEqual(repo_path("a/b.txt", "prefix"), "prefix/a/b.txt")
        self.assertEqual(repo_path("a/b.txt", "/prefix/"), "prefix/a/b.txt")

    def test_iter_files_ignores_sensitive_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "keep.txt").write_text("ok", encoding="utf-8")
            (root / ".env").write_text("HF_TOKEN=secret", encoding="utf-8")
            (root / ".git").mkdir()
            (root / ".git" / "config").write_text("private", encoding="utf-8")

            files = iter_files(root)

        self.assertEqual([file.rel_path for file in files], ["keep.txt"])

    def test_chunk_files_by_count_and_size(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index in range(4):
                (root / f"{index}.bin").write_bytes(b"x" * 5)
            files = iter_files(root)
            chunks = chunk_files(files, max_files_per_commit=2, max_bytes_per_commit=100)
            self.assertEqual([len(chunk) for chunk in chunks], [2, 2])

            chunks = chunk_files(files, max_files_per_commit=10, max_bytes_per_commit=6)
            self.assertEqual([len(chunk) for chunk in chunks], [1, 1, 1, 1])


if __name__ == "__main__":
    unittest.main()
