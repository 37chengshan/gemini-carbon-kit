# Prompt Template: Cloud Subagent Worker (`invoke_subagent`)

Pass a filled copy of this self-contained prompt in `invoke_subagent(description=...)` so the cloud subagent knows exactly how to read the repository from `Drive/gemini-dev/<project>/` and write structured changes back to `outbox/`.

---

```markdown
# Cloud Subtask: <SUBTASK_ID> (Project: <PROJECT_NAME>, Snapshot: <SNAPSHOT_ID>)

You are running in a cloud subagent environment without direct access to the user's local filesystem. Read the repository snapshot from Google Drive and write your output back to the Drive `outbox/` folder using `drive:*` tools.

## Drive References
- Drive Project Path: `Drive/gemini-dev/<PROJECT_NAME>/`
- Snapshot Context Bundle (`<SNAPSHOT_ID>-context.md`) File ID: `<CONTEXT_FILE_ID>`
- Snapshot Manifest (`<SNAPSHOT_ID>-manifest.json`) File ID: `<MANIFEST_FILE_ID>`
- Outbox Folder (`Drive/gemini-dev/<PROJECT_NAME>/outbox`) Folder ID: `<OUTBOX_FOLDER_ID>`

## Your Assignment
<INSERT_SPECIFIC_CODING_OR_REVIEW_OBJECTIVE_HERE>

## Execution Steps
1. Call `drive:read_file_content` on `<CONTEXT_FILE_ID>` and `<MANIFEST_FILE_ID>` to inspect the repository files and record the exact `sha256` of any file you plan to modify.
2. Complete the assigned implementation or review carefully. Touch only files within your assigned scope.
3. Create `<SUBTASK_ID>.result.json` inside `<OUTBOX_FOLDER_ID>` using `drive:create_file` (`mime_type: "application/json"`, `parent_id: "<OUTBOX_FOLDER_ID>"`, `title: "<SUBTASK_ID>.result.json"`) following this exact schema:
   ```json
   {
     "protocol": "gemini-carbon-drive-sync/v1",
     "subtask_id": "<SUBTASK_ID>",
     "snapshot_id": "<SNAPSHOT_ID>",
     "status": "done",
     "summary": "Concise summary of what changed and why",
     "changes": [
       {
         "action": "write",
         "path": "relative/path/from/repo/root.py",
         "base_sha256": "<sha256 from manifest.json, or null if new file>",
         "content": "<complete UTF-8 file content>"
       }
     ]
   }
   ```
4. Create `<SUBTASK_ID>.report.md` inside `<OUTBOX_FOLDER_ID>` (`mime_type: "text/markdown"`) documenting your design decisions, edge cases checked, and local verification commands the parent agent should run.
5. In your final chat response, return the Drive file IDs of `<SUBTASK_ID>.result.json` and `<SUBTASK_ID>.report.md` and a brief summary.
```
