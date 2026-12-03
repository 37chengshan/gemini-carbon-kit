# Prompt Template: Local Parent Coordinator (Google Drive Relay)

Use this template in your **local Gemini desktop session** when delegating repository coding, review, or refactoring subtasks to parallel cloud subagents via `invoke_subagent`.

---

```markdown
You are coordinating parallel cloud subagents on the local repository `<PROJECT_DIR>` (`<PROJECT_NAME>`).
Because cloud subagents cannot read local folders directly and only have `drive:*` tools, follow the `gemini-carbon-drive-sync/v1` workflow:

1. **Pack Local Snapshot (Zero-Popup)**:
   Run `gemdrive pack` locally with `RequiresNetworkAccess=false`:
   `gemdrive pack --project-dir <PROJECT_DIR> --staging-dir $GEMINI_WORKSPACE_DIR/drive-stage/<PROJECT_NAME> --snapshot-id <SNAPSHOT_ID>`

2. **Upload Snapshot to Google Drive (`Drive/gemini-dev/<PROJECT_NAME>/`)**:
   - Locate or create the Drive folder hierarchy `gemini-dev/<PROJECT_NAME>/snapshots` and `gemini-dev/<PROJECT_NAME>/outbox` using `drive:search_files` and `drive:create_file` (`mime_type: "application/vnd.google-apps.folder"`).
   - Upload `<SNAPSHOT_ID>-manifest.json` and `<SNAPSHOT_ID>-context.md` into `snapshots/` via `drive:create_file`, recording their returned Drive `file_id`s and `outbox` `folder_id`.

3. **Dispatch Parallel Cloud Subagents (`invoke_subagent`)**:
   Spawn one `invoke_subagent` per independent module or review track (pass explicit `SNAPSHOT_ID`, `MANIFEST_FILE_ID`, `CONTEXT_FILE_ID`, `OUTBOX_FOLDER_ID`, and a unique `SUBTASK_ID`, using the Cloud Subagent Worker template). Ensure subtasks touch disjoint files whenever possible.

4. **Collect, Verify, and Apply Locally**:
   - When all subagents complete, read `conversations:list(only_return_subagents=true)` and download each `<SUBTASK_ID>.result.json` + `<SUBTASK_ID>.report.md` from `outbox/` into `$GEMINI_WORKSPACE_DIR/drive-stage/<PROJECT_NAME>/outbox/` via `drive:download_file_content` or `drive:read_file_content`.
   - Run `gemdrive apply --project-dir <PROJECT_DIR> --manifest ... --result ... --dry-run` first, then apply without `--dry-run`.
   - Run the local test suite (`RequiresNetworkAccess=false`) to verify the integrated changes before marking the parent task `done`.
```
