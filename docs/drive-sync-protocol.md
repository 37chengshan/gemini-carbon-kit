# Google Drive Sync Protocol (`Drive/gemini-dev/<project>/`)

When a local Gemini desktop session spawns asynchronous subagents via `invoke_subagent`, those subagents execute in a **cloud runtime**: they have full access to Google Drive tools (`drive:search_files`, `drive:read_file_content`, `drive:download_file_content`, `drive:create_file`, `drive:update_file`) and web research tools, **but cannot directly read or write your local disk**.

The **Drive Sync Protocol (`gemini-carbon-drive-sync/v1`)** bridges that boundary cleanly so multiple cloud subagents can inspect, review, or implement changes against a local repository in parallel without stepping on each other or leaking secrets.

## Architecture

```mermaid
sequenceDiagram
    participant LocalRepo as "Local Repo (Mac / Win)"
    participant GemDrive as "gemdrive CLI"
    participant Parent as "Parent Gemini Agent (Local)"
    participant Drive as "Google Drive (gemini-dev/<project>)"
    participant Sub as "Cloud Subagents (1..N)"

    LocalRepo->>GemDrive: "gemdrive pack --project-dir ."
    GemDrive-->>Parent: "manifest.json + context.md + bundle.tar.gz"
    Parent->>Drive: "Upload to Drive/gemini-dev/<project>/snapshots/"
    Parent->>Sub: "invoke_subagent (snapshot IDs + Drive file IDs)"
    Sub->>Drive: "Read context.md or download bundle.tar.gz"
    Sub->>Drive: "Write outbox/<subtask_id>.result.json + .report.md"
    Sub-->>Parent: "Wakeup on completion"
    Parent->>Drive: "Download outbox/<subtask_id>.result.json"
    Parent->>GemDrive: "gemdrive apply --manifest ... --result ..."
    GemDrive->>LocalRepo: "Verify base SHA-256 & write files"
```

## Directory Layout on Google Drive

Every synced repository lives under a dedicated folder `Drive/gemini-dev/<project>/`:

```text
Drive/
└── gemini-dev/
    └── <project>/
        ├── snapshots/
        │   ├── <snapshot_id>-manifest.json   # Per-file SHA-256 hashes & sizes
        │   ├── <snapshot_id>-context.md      # Indexed plain-text bundle (readable via drive:read_file_content)
        │   └── <snapshot_id>-bundle.tar.gz   # Gzipped tarball (extractable in cloud VM via drive:download_file_content)
        ├── tasks/
        │   └── <subtask_id>.spec.md          # Optional detailed task spec if too long for prompt
        └── outbox/
            ├── <subtask_id>.result.json      # Structured file edits + base SHA-256 hashes
            └── <subtask_id>.report.md        # Human-readable review, test logs, and rationale
```

### Why Both `context.md` and `bundle.tar.gz`?

- **Small-to-medium codebases or read-only audits**: Cloud subagents can call `drive:read_file_content` directly on `<snapshot_id>-context.md` in a single turn with zero VM extraction overhead.
- **Multi-file refactors or running cloud VM tests**: Cloud subagents can call `drive:download_file_content` on `<snapshot_id>-bundle.tar.gz`, extract it in their sandbox (`tar -xzf`), run tests, and generate exact file outputs.

## Schemas

### 1. Snapshot Manifest (`<snapshot_id>-manifest.json`)

Generated automatically by `gemdrive pack`:

```json
{
  "protocol": "gemini-carbon-drive-sync/v1",
  "project": "my-service",
  "snapshot_id": "snap-20261202-190000",
  "created_at": "2026-12-02T19:00:00Z",
  "drive_folder": "gemini-dev/my-service",
  "file_count": 14,
  "files": [
    {
      "path": "src/auth.py",
      "sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
      "size": 2480,
      "binary": false
    }
  ]
}
```

### 2. Cloud Subagent Result (`outbox/<subtask_id>.result.json`)

Each cloud subagent writes exclusively to its own `<subtask_id>.result.json` (never mutating shared snapshot files, eliminating write races across parallel subagents):

```json
{
  "protocol": "gemini-carbon-drive-sync/v1",
  "subtask_id": "sub-auth-refactor",
  "snapshot_id": "snap-20261202-190000",
  "status": "done",
  "summary": "Extracted token validation helper and added expiry clock-skew unit tests.",
  "changes": [
    {
      "action": "write",
      "path": "src/auth.py",
      "base_sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
      "content": "\"\"\"Updated auth module.\"\"\"\n..."
    },
    {
      "action": "write",
      "path": "tests/test_auth.py",
      "base_sha256": null,
      "content": "import unittest\n..."
    }
  ]
}
```

Supported `action` values:
- `"write"`: Creates or replaces `path` with full UTF-8 `content`. If `base_sha256` is supplied (or `path` existed in `manifest.json`), `gemdrive apply` verifies the local file still matches `base_sha256` before overwriting.
- `"delete"`: Removes `path` if its current local SHA-256 matches `base_sha256`.

## Safety & Conflict Guarantees

1. **Secret & Noise Filtering on Pack**: `gemdrive pack` honors `.gitignore` and automatically excludes `.git/`, `.gemini-tasks/`, `node_modules/`, virtualenvs, `.env*`, `*.pem`, `*.key`, `*secret*`, and `*credentials*`.
2. **Path Traversal Protection on Apply**: `gemdrive apply` resolves every `path` against `--project-dir` and rejects absolute paths, `..` escapes, or symlink escapes outside the repository root.
3. **Optimistic Concurrency via Base SHA-256**: Before writing a single byte, `gemdrive apply` preflights all changes against the local working tree. If any target file drifted locally after `pack`, the entire apply aborts cleanly and reports `conflicts` unless `--force` is explicitly passed.

## End-to-End Local CLI Commands

```bash
# 1. Pack local repo into a staging folder (or a mounted Google Drive folder)
python3 scripts/drive_sync.py pack \
  --project-dir /path/to/my-service \
  --staging-dir /tmp/gemini-drive-stage/my-service \
  --snapshot-id snap-01

# 2. Preview incoming cloud subagent result without modifying files
python3 scripts/drive_sync.py apply \
  --project-dir /path/to/my-service \
  --manifest /tmp/gemini-drive-stage/my-service/snapshots/snap-01-manifest.json \
  --result /tmp/gemini-drive-stage/my-service/outbox/sub-auth-refactor.result.json \
  --dry-run

# 3. Apply verified changes to local working tree
python3 scripts/drive_sync.py apply \
  --project-dir /path/to/my-service \
  --manifest /tmp/gemini-drive-stage/my-service/snapshots/snap-01-manifest.json \
  --result /tmp/gemini-drive-stage/my-service/outbox/sub-auth-refactor.result.json
```

Prompt templates for both the local parent session and cloud subagents are located in [`prompts/drive-sync/`](../prompts/drive-sync/).
