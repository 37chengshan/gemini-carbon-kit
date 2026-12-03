"""Local <-> Google Drive sync helper for collaborating with cloud-only Gemini subagents.

Workflow:
  1. Parent local agent runs `gemdrive pack --project-dir . --staging-dir <dir>`
     producing:
       - snapshots/<snapshot_id>-manifest.json  (SHA-256 per file)
       - snapshots/<snapshot_id>-context.md     (plain-text readable bundle for `drive:read_file_content`)
       - snapshots/<snapshot_id>-bundle.tar.gz  (archive for `drive:download_file_content` in cloud VM)
  2. Parent uploads snapshot files to `Drive/gemini-dev/<project>/snapshots/` via `drive:create_file`
     (or writes directly to a mounted Google Drive folder) and spawns cloud subagents.
  3. Cloud subagents write `<subtask_id>.result.json` + `<subtask_id>.report.md` to `outbox/`.
  4. Parent downloads `outbox/<subtask_id>.result.json` and runs
     `gemdrive apply --project-dir . --manifest <manifest.json> --result <result.json>`
     which verifies base SHA-256 hashes, blocks path traversal, and applies changes cleanly.
"""

from __future__ import annotations

import fnmatch
import hashlib
import io
import json
import os
import tarfile
import time
from pathlib import Path
from typing import Any


DEFAULT_IGNORE_PATTERNS: tuple[str, ...] = (
    ".git",
    ".git/**",
    ".gemini-tasks",
    ".gemini-tasks/**",
    "__pycache__",
    "**/__pycache__/**",
    "*.pyc",
    "*.pyo",
    "node_modules",
    "**/node_modules/**",
    ".venv",
    "venv",
    "dist",
    "build",
    "*.egg-info",
    ".DS_Store",
    "Thumbs.db",
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*secret*",
    "*credentials*",
    "video/out/**",
)

BINARY_EXTENSIONS: tuple[str, ...] = (
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".pdf",
    ".zip",
    ".gz",
    ".tar",
    ".mp4",
    ".mov",
    ".mp3",
    ".wav",
    ".woff",
    ".woff2",
    ".ttf",
    ".otf",
    ".exe",
    ".dll",
    ".so",
    ".dylib",
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _load_gitignore_patterns(project_dir: Path) -> list[str]:
    gi = project_dir / ".gitignore"
    if not gi.exists():
        return []
    patterns: list[str] = []
    for raw in gi.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("!"):
            continue
        cleaned = line.rstrip("/")
        patterns.append(cleaned)
        patterns.append(f"**/{cleaned}")
        patterns.append(f"{cleaned}/**")
    return patterns


def should_ignore(rel_posix: str, extra_patterns: list[str] | None = None) -> bool:
    patterns = list(DEFAULT_IGNORE_PATTERNS) + (extra_patterns or [])
    parts = rel_posix.split("/")
    for pat in patterns:
        if fnmatch.fnmatch(rel_posix, pat):
            return True
        if any(fnmatch.fnmatch(part, pat) for part in parts):
            return True
    return False


def _safe_resolve_inside(root: Path, rel_path: str) -> Path:
    if not rel_path or os.path.isabs(rel_path):
        raise ValueError(f"path must be relative: {rel_path!r}")
    root_resolved = root.resolve()
    candidate = (root_resolved / rel_path).resolve()
    if candidate == root_resolved or not candidate.is_relative_to(root_resolved):
        raise ValueError(f"path escapes project root: {rel_path!r}")
    return candidate


def _is_probably_binary(path: Path, raw: bytes) -> bool:
    if path.suffix.lower() in BINARY_EXTENSIONS:
        return True
    return b"\x00" in raw[:8192]


def pack_snapshot(
    project_dir: str | Path,
    staging_dir: str | Path,
    project_name: str | None = None,
    snapshot_id: str | None = None,
    max_file_bytes: int = 512_000,
) -> dict[str, Any]:
    """Package a local project into a Drive-ready snapshot (manifest + readable markdown + tar.gz)."""
    root = Path(project_dir).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"project directory does not exist: {root}")

    proj = project_name or root.name
    snap_id = snapshot_id or time.strftime("snap-%Y%m%d-%H%M%S")
    stage = Path(staging_dir).expanduser().resolve()
    snapshots_dir = stage / "snapshots"
    outbox_dir = stage / "outbox"
    tasks_dir = stage / "tasks"
    for d in (snapshots_dir, outbox_dir, tasks_dir):
        d.mkdir(parents=True, exist_ok=True)

    gi_patterns = _load_gitignore_patterns(root)
    files_meta: list[dict[str, Any]] = []
    context_sections: list[str] = [
        f"# Gemini Drive Snapshot: `{proj}` (`{snap_id}`)",
        "",
        f"- Created (UTC): `{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}`",
        f"- Drive Convention Path: `Drive/gemini-dev/{proj}/`",
        "",
        "## File Index",
        "",
    ]
    file_bodies: list[str] = []

    tar_path = snapshots_dir / f"{snap_id}-bundle.tar.gz"
    with tarfile.open(tar_path, "w:gz") as tar:
        for file_path in sorted(root.rglob("*")):
            if file_path.is_dir() or file_path.is_symlink():
                continue
            rel_posix = file_path.relative_to(root).as_posix()
            if should_ignore(rel_posix, gi_patterns):
                continue
            raw = file_path.read_bytes()
            if len(raw) > max_file_bytes:
                continue

            digest = sha256_bytes(raw)
            binary = _is_probably_binary(file_path, raw)
            files_meta.append(
                {
                    "path": rel_posix,
                    "sha256": digest,
                    "size": len(raw),
                    "binary": binary,
                }
            )
            context_sections.append(f"- `{rel_posix}` ({len(raw)} bytes, sha256 `{digest[:12]}`)")

            info = tarfile.TarInfo(name=rel_posix)
            info.size = len(raw)
            info.mtime = int(file_path.stat().st_mtime)
            tar.addfile(info, io.BytesIO(raw))

            if not binary:
                ext = file_path.suffix.lstrip(".") or "text"
                text = raw.decode("utf-8", errors="replace")
                file_bodies.append(
                    f"### FILE: `{rel_posix}` (sha256: `{digest}`)\n\n````{ext}\n{text.rstrip()}\n````\n"
                )

    context_md_path = snapshots_dir / f"{snap_id}-context.md"
    context_md_path.write_text(
        "\n".join(context_sections) + "\n\n## File Contents\n\n" + "\n".join(file_bodies),
        encoding="utf-8",
    )

    manifest = {
        "protocol": "gemini-carbon-drive-sync/v1",
        "project": proj,
        "snapshot_id": snap_id,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "drive_folder": f"gemini-dev/{proj}",
        "file_count": len(files_meta),
        "files": files_meta,
    }
    manifest_path = snapshots_dir / f"{snap_id}-manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "project": proj,
        "snapshot_id": snap_id,
        "file_count": len(files_meta),
        "manifest_path": str(manifest_path),
        "context_md_path": str(context_md_path),
        "bundle_tar_path": str(tar_path),
        "outbox_dir": str(outbox_dir),
    }


def apply_result(
    project_dir: str | Path,
    result_path: str | Path,
    manifest_path: str | Path | None = None,
    dry_run: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    """Apply a cloud subagent's `<subtask_id>.result.json` back to the local project directory.

    Result JSON schema:
      {
        "protocol": "gemini-carbon-drive-sync/v1",
        "subtask_id": "sub-1",
        "snapshot_id": "snap-...",
        "status": "done",
        "summary": "...",
        "changes": [
          {
            "action": "write" | "delete",
            "path": "src/foo.py",
            "base_sha256": "<optional sha256 from snapshot>",
            "content": "<full new UTF-8 file content for action=write>"
          }
        ]
      }
    """
    root = Path(project_dir).expanduser().resolve()
    res_data = json.loads(Path(result_path).expanduser().read_text(encoding="utf-8"))

    manifest_hashes: dict[str, str] = {}
    if manifest_path:
        mdata = json.loads(Path(manifest_path).expanduser().read_text(encoding="utf-8"))
        manifest_hashes = {entry["path"]: entry["sha256"] for entry in mdata.get("files", [])}

    applied: list[dict[str, str]] = []
    conflicts: list[dict[str, str]] = []

    changes = res_data.get("changes", [])
    if not isinstance(changes, list):
        raise ValueError("invalid result JSON: 'changes' must be a list")

    # Validate all paths and check for base-hash drift first (atomic preflight)
    prepared: list[tuple[str, Path, str, str | None]] = []
    for item in changes:
        action = str(item.get("action") or "write").lower()
        rel_path = str(item.get("path") or "")
        if action not in ("write", "delete"):
            raise ValueError(f"unsupported change action {action!r} for {rel_path!r}")

        target = _safe_resolve_inside(root, rel_path)
        expected_base = item.get("base_sha256") or manifest_hashes.get(rel_path)

        if not force and expected_base:
            if target.exists():
                current_sha = sha256_bytes(target.read_bytes())
                if current_sha != expected_base:
                    conflicts.append(
                        {
                            "path": rel_path,
                            "reason": "local_file_modified_since_snapshot",
                            "expected_sha256": expected_base,
                            "actual_sha256": current_sha,
                        }
                    )
                    continue
            elif action == "delete":
                conflicts.append({"path": rel_path, "reason": "file_already_missing"})
                continue

        content = item.get("content")
        if action == "write" and not isinstance(content, str):
            raise ValueError(f"write change for {rel_path!r} is missing string 'content'")

        prepared.append((action, target, rel_path, content))

    if conflicts and not force:
        return {
            "ok": False,
            "subtask_id": res_data.get("subtask_id"),
            "dry_run": dry_run,
            "applied": [],
            "conflicts": conflicts,
        }

    for action, target, rel_path, content in prepared:
        if not dry_run:
            if action == "write":
                assert content is not None
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
            elif action == "delete" and target.exists():
                target.unlink()
        applied.append({"action": action, "path": rel_path})

    return {
        "ok": True,
        "subtask_id": res_data.get("subtask_id"),
        "snapshot_id": res_data.get("snapshot_id"),
        "dry_run": dry_run,
        "applied": applied,
        "conflicts": conflicts,
    }


def inspect_staging(staging_dir: str | Path) -> dict[str, Any]:
    """List snapshots and cloud subagent results present in a local Drive staging directory."""
    stage = Path(staging_dir).expanduser().resolve()
    snapshots = sorted(p.name for p in (stage / "snapshots").glob("*-manifest.json")) if (stage / "snapshots").exists() else []
    results = sorted(p.name for p in (stage / "outbox").glob("*.result.json")) if (stage / "outbox").exists() else []
    reports = sorted(p.name for p in (stage / "outbox").glob("*.report.md")) if (stage / "outbox").exists() else []
    return {
        "staging_dir": str(stage),
        "snapshots": snapshots,
        "outbox_results": results,
        "outbox_reports": reports,
    }
