"""Register, review and explicitly clean completed FPA development scratch."""
import argparse
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
from uuid import uuid4

CATEGORIES = ("test", "browser-profile", "generated-cache", "build-stage", "package-extract")
PROTECTED_NAMES = {".git", ".env", ".storage", ".venv", "pyvenv.cfg", "secrets.yaml"}
PROTECTED_SUFFIXES = {".zip", ".rar", ".7z", ".tar", ".gz", ".xz", ".bz2", ".whl", ".sha256",
                      ".gitbundle", ".pem", ".key", ".pfx", ".kdbx"}
TASK_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
ID_PATTERN = re.compile(r"[0-9a-f]{32}")
AUTHORITY = "FPA-STORAGE-01 standing disposable scratch"


class Hold(ValueError):
    """A cleanup prerequisite requires review."""


def utc_now():
    return datetime.now(timezone.utc)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def plain(path, directory):
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400
            or not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))):
        raise Hold(f"Unexpected entry type or link: {path}")
    if not directory and info.st_nlink != 1:
        raise Hold(f"Hard-linked file: {path}")
    return info


def present(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def ancestors(path, reject_git=False):
    if not path.is_absolute() or ".." in path.parts or path.resolve(strict=True) != path:
        raise Hold(f"Unexpected resolved path: {path}")
    for item in (path, *path.parents):
        plain(item, True)
        if reject_git and present(item / ".git"):
            raise Hold(f"Git workspace boundary: {item}")


def signature(info):
    return [info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino, info.st_dev]


def check_default_stream(path):
    """Hold files or directories carrying additional NTFS streams."""
    if os.name != "nt":
        return

    class StreamData(ctypes.Structure):
        _fields_ = [("size", ctypes.c_longlong), ("name", wintypes.WCHAR * 296)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    first = kernel.FindFirstStreamW
    first.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(StreamData), wintypes.DWORD]
    first.restype = wintypes.HANDLE
    next_stream = kernel.FindNextStreamW
    next_stream.argtypes = [wintypes.HANDLE, ctypes.POINTER(StreamData)]
    close = kernel.FindClose
    close.argtypes = [wintypes.HANDLE]
    result = StreamData()
    handle = first(str(path), 0, ctypes.byref(result), 0)
    if handle == ctypes.c_void_p(-1).value:
        if ctypes.get_last_error() == 38:  # Directory with no streams.
            return
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if result.name != "::$DATA" or next_stream(handle, ctypes.byref(result)):
            raise Hold(f"Alternate data stream requires review: {path}")
        if ctypes.get_last_error() != 38:
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        close(handle)


def file_snapshot(path):
    before = plain(path, False)
    check_default_stream(path)
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        opened = os.fstat(stream.fileno())
        if (opened.st_dev, opened.st_ino, opened.st_size) != (before.st_dev, before.st_ino, before.st_size):
            raise Hold(f"Changed during read: {path}")
    if signature(plain(path, False)) != signature(before):
        raise Hold(f"Path changed during read: {path}")
    return {"bytes": before.st_size, "sha256": digest, "stat": signature(before)}


def inspect_tree(root):
    dirs = []
    files = {}
    stack = [root]
    while stack:
        folder = stack.pop()
        plain(folder, True)
        check_default_stream(folder)
        if folder != root:
            dirs.append(folder.relative_to(root).as_posix())
        with os.scandir(folder) as entries:
            for entry in sorted(entries, key=lambda item: item.name.casefold()):
                item = Path(entry.path)
                if (item.name.casefold() in PROTECTED_NAMES or item.suffix.casefold() in PROTECTED_SUFFIXES
                        or ":" in item.name):
                    raise Hold(f"Protected entry requires separate review: {item}")
                if entry.is_dir(follow_symlinks=False):
                    plain(item, True)
                    stack.append(item)
                else:
                    files[item.relative_to(root).as_posix()] = file_snapshot(item)
    return {"dirs": sorted(dirs), "files": files}


def exclusive_delete_probe(path):
    """Request exclusive access without writing or setting delete disposition."""
    if os.name != "nt":
        raise Hold("Cleanup requires Windows handle checks")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    create.restype = wintypes.HANDLE
    handle = create(str(path), 0x10000 | 0x80, 0, None, 3, 0x02200000, None)
    if handle == ctypes.c_void_p(-1).value:
        raise Hold(f"Exclusive/delete access refused for {path}: {ctypes.WinError(ctypes.get_last_error())}")
    close = kernel.CloseHandle
    close.argtypes = [wintypes.HANDLE]
    if not close(handle):
        raise ctypes.WinError(ctypes.get_last_error())


def registered_worktrees():
    """Read the authoritative checkout's registrations without changing Git state."""
    checkout = Path(__file__).resolve().parents[2]
    configured = os.environ.get("FPA_HOUSEKEEPING_GIT")
    if configured and not Path(configured).is_absolute():
        raise Hold("FPA_HOUSEKEEPING_GIT must be an absolute executable path")
    git = configured or shutil.which("git")
    if not git:
        raise Hold("Git is unavailable for the worktree containment check")

    env = {key: value for key, value in os.environ.items()
           if key.upper() not in {"GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE"}
           and not key.upper().startswith("GIT_CONFIG")}
    try:
        result = subprocess.run(
            [git, "--no-optional-locks", "-c", f"safe.directory={checkout.as_posix()}",
             "-C", str(checkout), "worktree", "list", "--porcelain", "-z"],
            capture_output=True, check=True, timeout=15, env=env,
        )
    except subprocess.SubprocessError as error:
        raise Hold("Git worktree containment check failed") from error
    worktrees = [Path(os.fsdecode(value.removeprefix(b"worktree "))).resolve()
                 for value in result.stdout.split(b"\0") if value.startswith(b"worktree ")]
    if checkout not in worktrees:
        raise Hold("Git did not confirm the authoritative checkout")
    return worktrees


class Scratch:
    def __init__(self, base):
        self.base = base
        self.control = base / "_control"

    def ensure_base(self, create=False):
        ancestors(self.base.parent, reject_git=True)
        if create:
            self.base.mkdir(exist_ok=True)
        ancestors(self.base, reject_git=True)

    def control_dir(self, create=False):
        self.ensure_base(create)
        if create:
            self.control.mkdir(exist_ok=True)
        ancestors(self.control, reject_git=True)

    def read(self, path):
        plain(path, False)
        return json.loads(path.read_text(encoding="utf-8"))

    def write(self, path, value):
        with path.open("x", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())

    def register(self, category, task):
        if category not in CATEGORIES or not TASK_PATTERN.fullmatch(task):
            raise Hold("Invalid category or task identifier")
        self.control_dir(create=True)
        directory = self.base / category
        directory.mkdir(exist_ok=True)
        ancestors(directory, reject_git=True)
        token = uuid4().hex
        leaf = directory / token
        leaf.mkdir()
        info = plain(leaf, True)
        self.write(self.control / f"{token}.registration.json", {
            "version": 1, "id": token, "category": category, "task": task, "created_utc": utc_now().isoformat(),
            "identity": [info.st_dev, info.st_ino],
        })
        return {"id": token, "path": str(leaf)}

    def registration(self, token):
        if not ID_PATTERN.fullmatch(token):
            raise Hold("Invalid scratch ID")
        self.control_dir()
        item = self.read(self.control / f"{token}.registration.json")
        if item.get("id") != token or item.get("version") != 1 or item.get("category") not in CATEGORIES:
            raise Hold("Invalid registration")
        return item

    def leaf(self, item):
        root = self.base / item["category"] / item["id"]
        ancestors(root, reject_git=True)
        info = plain(root, True)
        if not info.st_ino or [info.st_dev, info.st_ino] != item["identity"]:
            raise Hold(f"Registered directory identity changed: {root}")
        return root

    @contextmanager
    def lock(self, token):
        self.registration(token)
        path = self.control / f"{token}.lock"
        path.mkdir()
        try:
            yield
        finally:
            path.rmdir()

    def evidence(self, path):
        if not path.is_absolute() or ".." in path.parts or path.is_relative_to(self.base):
            raise Hold("Use an absolute retained evidence path outside scratch")
        ancestors(path.parent)
        info = file_snapshot(path)
        if not info["bytes"]:
            raise Hold("Retained evidence is empty")
        return {"path": str(path), "sha256": info["sha256"]}

    def seal(self, token, evidence_paths):
        if not evidence_paths:
            raise Hold("At least one retained completion record is required")
        with self.lock(token):
            item = self.registration(token)
            root = self.leaf(item)
            retained = [self.evidence(path) for path in evidence_paths]
            record = {"registration": item, "evidence": retained, "tree": fingerprint(inspect_tree(root)),
                      "confirmation": "synthetic/reproducible only; required evidence retained; task and consumers stopped"}
            self.write(self.control / f"{token}.seal.json", record)
            return record

    def plan(self, token):
        item = self.registration(token)
        root = self.leaf(item)
        if any(root.is_relative_to(worktree) or worktree.is_relative_to(root)
               for worktree in registered_worktrees()):
            raise Hold(f"Registered Git worktree overlaps scratch: {root}")
        seal = self.read(self.control / f"{token}.seal.json")
        if seal["registration"] != item or not seal["evidence"]:
            raise Hold("Seal does not describe this registration")
        for record in seal["evidence"]:
            if self.evidence(Path(record["path"])) != record:
                raise Hold("Retained evidence checksum changed")
        tree = inspect_tree(root)
        if fingerprint(tree) != seal["tree"]:
            raise Hold("Scratch contents changed after completion")
        return {"root": str(root), "seal": seal, "tree": tree,
                "files": len(tree["files"]), "logical_bytes": sum(row["bytes"] for row in tree["files"].values())}

    def inventory(self):
        if not present(self.base):
            ancestors(self.base.parent, reject_git=True)
            return {"base": str(self.base), "volume_free_bytes": shutil.disk_usage(self.base.parent).free,
                    "files": 0, "logical_bytes": 0, "registrations": [], "review": [], "retained_receipts": 0}
        self.ensure_base()
        review = []
        items = []
        known = set()
        receipts = 0
        if present(self.control):
            self.control_dir()
            receipts = sum(1 for _ in self.control.glob("*.cleanup.jsonl"))
            for path in sorted(self.control.glob("*.registration.json")):
                token = path.name.removesuffix(".registration.json")
                try:
                    item = self.registration(token)
                    known.add((item["category"], token))
                    if present(self.control / f"{token}.cleanup.jsonl"):
                        leaf = self.base / item["category"] / token
                        items.append({"id": token, "state": "review cleanup receipt" if present(leaf) else "removed; receipt retained"})
                        continue
                    tree = inspect_tree(self.leaf(item))
                    sealed = present(self.control / f"{token}.seal.json")
                    expired = utc_now() - datetime.fromisoformat(item["created_utc"]) >= timedelta(days=7)
                    items.append({"id": token, "task": item["task"], "category": item["category"],
                                  "files": len(tree["files"]), "logical_bytes": sum(row["bytes"] for row in tree["files"].values()),
                                  "state": "sealed" if sealed else "open", "review_due": expired})
                except (Hold, OSError, KeyError, TypeError, ValueError) as error:
                    review.append({"id": token, "reason": str(error)})
        for entry in self.base.iterdir():
            if entry == self.control:
                continue
            if entry.name not in CATEGORIES:
                review.append({"path": str(entry), "reason": "unregistered category"})
                continue
            try:
                plain(entry, True)
                for leaf in entry.iterdir():
                    if (entry.name, leaf.name) not in known:
                        review.append({"path": str(leaf), "reason": "unregistered scratch"})
            except (Hold, OSError) as error:
                review.append({"path": str(entry), "reason": str(error)})
        return {"base": str(self.base), "volume_free_bytes": shutil.disk_usage(self.base).free,
                "files": sum(item.get("files", 0) for item in items),
                "logical_bytes": sum(item.get("logical_bytes", 0) for item in items),
                "registrations": items, "review": review, "retained_receipts": receipts}

    def apply(self, token, plan_digest, *, consumers_cleared=False):
        if not consumers_cleared:
            raise Hold("Current consumer clearance is required")
        with self.lock(token):
            plan = self.plan(token)
            if fingerprint(plan) != plan_digest:
                raise Hold("Current plan differs from the reviewed dry-run digest")
            root = Path(plan["root"])
            tree = plan["tree"]
            dirs = [root / name for name in tree["dirs"]] + [root]
            for path in [*dirs, *(root / name for name in tree["files"])]:
                exclusive_delete_probe(path)
            if self.plan(token) != plan:
                raise Hold("Plan changed during handle checks")
            free_before = shutil.disk_usage(root).free
            removed_files = removed_bytes = 0
            receipt = self.control / f"{token}.cleanup.jsonl"
            with receipt.open("x", encoding="utf-8") as stream:
                def log(row):
                    stream.write(json.dumps(row) + "\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                started = {"utc": utc_now().isoformat(), "plan_sha256": plan_digest, "authority": AUTHORITY,
                           "consumers_cleared": True, "root": str(root), "files_before": plan["files"],
                           "logical_bytes_before": plan["logical_bytes"], "volume_free_before": free_before}
                log({"state": "started", **started, "reviewed_tree": tree})
                try:
                    for name, expected in tree["files"].items():
                        path = root / name
                        ancestors(path.parent, reject_git=True)
                        if file_snapshot(path) != expected:
                            raise Hold(f"File changed immediately before cleanup: {path}")
                        exclusive_delete_probe(path)
                        path.unlink()
                        removed_files += 1
                        removed_bytes += expected["bytes"]
                    for path in sorted(dirs, key=lambda item: len(item.parts), reverse=True):
                        ancestors(path, reject_git=True)
                        exclusive_delete_probe(path)
                        path.rmdir()
                except (Hold, OSError) as error:
                    log({"state": "stopped", "reason": str(error)})
                    raise
                finally:
                    absent = not present(root)
                    after = shutil.disk_usage(self.base).free
                    measured = {"finished_utc": utc_now().isoformat(), "files_removed": removed_files,
                                "logical_bytes_removed": removed_bytes, "volume_free_after": after,
                                "volume_free_change": after - free_before, "root_absent": absent,
                                "files_after": 0 if absent else None}
                    log({"state": "measurement", **measured})

            result = {"receipt": str(receipt), **measured}
            try:
                if not absent or removed_files != plan["files"] or removed_bytes != plan["logical_bytes"]:
                    raise Hold("Removal totals did not match the reviewed plan")
                seal = plan["seal"]
                compact = self.control / f"{token}.compact.jsonl"
                with compact.open("x", encoding="utf-8") as stream:
                    stream.write(json.dumps({"state": "complete", **started, **measured,
                                             "registration": seal["registration"],
                                             "evidence": seal["evidence"], "tree_sha256": seal["tree"]}) + "\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(compact, receipt)
                for suffix, expected in (("registration.json", seal["registration"]), ("seal.json", seal)):
                    path = self.control / f"{token}.{suffix}"
                    if self.read(path) != expected:
                        raise Hold(f"Control record changed: {path}")
                    path.unlink()
            except (Hold, OSError, ValueError) as error:
                result["receipt_followup"] = str(error)
            return result


def scratch_base():
    checkout = Path(__file__).resolve().parents[2]
    project = checkout.parent.parent if checkout.parent.name == ".worktrees" else checkout
    return project.parent / "FPA_Dev_Scratch"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action")
    commands.add_parser("inventory")
    register = commands.add_parser("register")
    register.add_argument("--task", required=True)
    register.add_argument("--category", required=True, choices=CATEGORIES)
    seal = commands.add_parser("seal")
    seal.add_argument("id")
    seal.add_argument("--evidence", type=Path, action="append", required=True)
    seal.add_argument("--confirm-synthetic-and-stopped", required=True, action="store_true")
    review = commands.add_parser("dry-run")
    review.add_argument("id")
    apply = commands.add_parser("apply")
    apply.add_argument("id")
    apply.add_argument("--plan-digest", "--approved-digest", dest="plan_digest", required=True)
    apply.add_argument("--confirm-consumers-clear", required=True, action="store_true")
    args = parser.parse_args()
    scratch = Scratch(scratch_base())
    try:
        if args.action in (None, "inventory"):
            result = scratch.inventory()
        elif args.action == "register":
            result = scratch.register(args.category, args.task)
        elif args.action == "seal":
            result = scratch.seal(args.id, args.evidence)
        elif args.action == "dry-run":
            plan = scratch.plan(args.id)
            result = {"plan_sha256": fingerprint(plan), **plan}
        else:
            result = scratch.apply(args.id, args.plan_digest, consumers_cleared=args.confirm_consumers_clear)
    except (Hold, OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"Hold: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
