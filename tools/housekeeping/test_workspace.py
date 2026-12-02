"""Synthetic storage lifecycle and scope checks."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workspace import Hold, Scratch, check_default_stream, exclusive_delete_probe, fingerprint


class HousekeepingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.parent = Path(temp.name).resolve()
        self.scratch = Scratch(self.parent / "FPA_Dev_Scratch")
        self.evidence = self.parent / "completion.txt"
        self.evidence.write_text("Synthetic verification passed.\n", encoding="utf-8")

    def new(self):
        item = self.scratch.register("test", "synthetic-check")
        return item["id"], Path(item["path"])

    def sealed(self):
        token, root = self.new()
        folder = root / "test-output"
        folder.mkdir()
        path = folder / "sample.txt"
        path.write_bytes(b"synthetic")
        self.scratch.seal(token, [self.evidence])
        return token, root, path, fingerprint(self.scratch.plan(token))

    def test_inventory_does_not_create_or_adopt(self):
        self.assertEqual(self.scratch.inventory()["registrations"], [])
        self.assertFalse(self.scratch.base.exists())
        token, root = self.new()
        unknown = root.parent / "prior-output"
        unknown.mkdir()
        report = self.scratch.inventory()
        self.assertEqual(report["registrations"][0]["id"], token)
        self.assertIn({"path": str(unknown), "reason": "unregistered scratch"}, report["review"])

    def test_scope_rejects_checkout(self):
        (self.parent / ".git").mkdir()
        with self.assertRaisesRegex(Hold, "Git workspace"):
            self.new()

    def test_requires_external_evidence(self):
        token, root = self.new()
        generated = root / "completion.txt"
        generated.write_bytes(b"synthetic")
        with self.assertRaisesRegex(Hold, "outside scratch"):
            self.scratch.seal(token, [generated])
        self.assertTrue(root.exists())

    def test_blocks_protected_and_nested_git(self):
        for name in ("accepted.zip", "pyvenv.cfg", ".git"):
            with self.subTest(name=name):
                token, root = self.new()
                (root / name).write_bytes(b"fixture")
                with self.assertRaisesRegex(Hold, "Protected|Git workspace"):
                    self.scratch.seal(token, [self.evidence])

    def test_refuses_hard_links(self):
        token, root = self.new()
        original = self.parent / "retained.txt"
        original.write_bytes(b"synthetic")
        os.link(original, root / "alias")
        with self.assertRaisesRegex(Hold, "Hard-linked"):
            self.scratch.seal(token, [self.evidence])
        self.assertTrue(original.exists())

    def test_refuses_alternate_data_streams(self):
        token, root = self.new()
        file = root / "sample.txt"
        file.write_bytes(b"synthetic")
        if os.name != 'nt':
            # POSIX has no NTFS streams; never call a Windows API there.
            with patch('workspace.ctypes.WinDLL',create=True,side_effect=AssertionError('Windows API on POSIX')):
                check_default_stream(file)
            return
        Path(f"{file}:extra").write_bytes(b"synthetic stream")
        with self.assertRaisesRegex(Hold, "Alternate data stream"):
            self.scratch.seal(token, [self.evidence])

    def test_refuses_changed_contents_and_evidence(self):
        token, _, file, _ = self.sealed()
        file.write_bytes(b"changed")
        with self.assertRaisesRegex(Hold, "after completion|Changed during read"):
            self.scratch.plan(token)
        token, _, _, _ = self.sealed()
        self.evidence.write_bytes(b"modified")
        with self.assertRaisesRegex(Hold, "evidence checksum"):
            self.scratch.plan(token)

    def test_wrong_approval_and_path_escape(self):
        token, root, _, _ = self.sealed()
        with self.assertRaisesRegex(Hold, "dry-run digest"):
            self.scratch.apply(token, "0" * 64, consumers_cleared=True)
        with self.assertRaisesRegex(Hold, "Invalid scratch ID"):
            self.scratch.plan("../")
        self.assertTrue(root.exists())
        self.assertFalse((self.scratch.control / f"{token}.cleanup.jsonl").exists())

    def test_standing_authority_still_requires_consumer_clearance(self):
        token, root, _, plan_digest = self.sealed()
        with self.assertRaisesRegex(Hold, "consumer clearance"):
            self.scratch.apply(token, plan_digest)
        self.assertTrue(root.exists())

    def test_registered_worktree_overlap_stops_before_removal(self):
        token, root, _, plan_digest = self.sealed()
        with patch("workspace.registered_worktrees", return_value=[root]):
            with self.assertRaisesRegex(Hold, "worktree overlaps"):
                self.scratch.apply(token, plan_digest, consumers_cleared=True)
        self.assertTrue(root.exists())

    def test_live_handle_prevents_cleanup(self):
        token, root, path, approved = self.sealed()
        if os.name != 'nt':
            with path.open('rb'), self.assertRaisesRegex(Hold,'requires Windows handle checks'):
                self.scratch.apply(token,approved,consumers_cleared=True)
            self.assertTrue(root.exists())
            self.assertTrue(path.exists())
            return
        with path.open("rb"):
            with self.assertRaisesRegex(Hold, "Exclusive/delete access refused"):
                self.scratch.apply(token, approved, consumers_cleared=True)
        self.assertTrue(root.exists())

    def test_only_approved_tree_is_removed_and_logged(self):
        token, root, _, approved = self.sealed()
        _, other = self.new()
        if os.name != 'nt':
            with self.assertRaisesRegex(Hold,'requires Windows handle checks'):
                self.scratch.apply(token,approved,consumers_cleared=True)
            self.assertTrue(root.exists() and other.exists())
            self.assertFalse((self.scratch.control/f'{token}.cleanup.jsonl').exists())
            return
        result = self.scratch.apply(token, approved, consumers_cleared=True)
        self.assertFalse(root.exists())
        self.assertTrue(other.is_dir())
        self.assertTrue(self.evidence.is_file())
        self.assertEqual(result["files_removed"], 1)
        self.assertEqual(result["logical_bytes_removed"], 9)
        receipt = json.loads(Path(result["receipt"]).read_text())
        self.assertTrue(receipt["root_absent"])
        self.assertEqual(receipt["state"], "complete")
        self.assertTrue(receipt["authority"].startswith("FPA-STORAGE-01"))
        self.assertEqual(receipt["plan_sha256"], approved)
        self.assertNotIn("reviewed_tree", receipt)
        for name in (f"{token}.registration.json", f"{token}.seal.json", f"{token}.compact.jsonl"):
            self.assertFalse((self.scratch.control / name).exists())

    def test_new_content_stops_before_removal(self):
        token, root, _, approved = self.sealed()
        if os.name != 'nt':
            with self.assertRaisesRegex(Hold,'requires Windows handle checks'):
                self.scratch.apply(token,approved,consumers_cleared=True)
            self.assertTrue(root.exists())
            self.assertFalse((self.scratch.control/f'{token}.cleanup.jsonl').exists())
            return
        changed = False

        def add_file(path):
            nonlocal changed
            exclusive_delete_probe(path)
            if not changed:
                (root / "unexpected.txt").write_bytes(b"new")
                changed = True

        with patch("workspace.exclusive_delete_probe", side_effect=add_file):
            with self.assertRaisesRegex(Hold, "after completion|Changed during read"):
                self.scratch.apply(token, approved, consumers_cleared=True)
        self.assertTrue(root.exists())
        self.assertFalse((self.scratch.control / f"{token}.cleanup.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
