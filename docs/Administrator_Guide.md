# Organizing a GPC review

This guide covers GPC Core. The organizer supplies the workbooks and collects results privately. GPC has no central results database. This package contains only the general-purpose app, documentation and practice example.

## 1. Try the complete workflow

Follow [local setup](../README.md#run-locally) or use an approved deployment. Open a fresh tab with the [synthetic workbook](../examples/GPC_demo_EN-RU.xlsx). Use its six rows to rehearse a tie, a preference, a short comment, a skipped row and a recovery. Verify a download before closing the tab. In a fresh tab upload the unchanged original and your JSON, confirm the preview, finish the review and inspect both final files. Try ID 102 for an identical pair and ID 106 for line wrapping.

## 2. Build a clean workbook

Make a new unprotected XLSX with one visible sheet. Copy these five headers in order into row 1, using the example as a template.

| A | B | C | D | E |
|---|---|---|---|---|
| ID | Source | Translation 1 | Translation 2 | T2–T1 |

- Assign a unique, stable ID per row. Use text for identifiers with leading zeros. Keep the two translations aligned with their source. Paste values only. Preserve all original characters and spacing.
- Fill A–D continuously from row 2. Leave E blank. Do not add a header or values in F. GPC reserves F for Comment. Avoid blank rows, formulas, errors and merged cells. Previous valid scores in E are ignored.
- Remove names, system labels, prior highlights, comments, hidden sheets, external links and identifying metadata. Check filenames too. A new workbook is safer than hiding columns of a research master.
- The input limit is 10 MiB and 20,000 data rows. Complex archives have additional limits. JSON has an 8 MiB limit on both the file and expanded data. Test with realistic comment lengths and divide large jobs into smaller assignments beforehand.
- Keep a private, unchanged copy of each distributed file. Re-saving can change its fingerprint. Never use the completed six-column result to resume.

## 3. Choose settings before distributing work

The default is a five-point scale with timing off. No password is needed for this mode. A configured administrator password unlocks settings in the current tab only. It does not authenticate evaluators or set project-wide preferences. Do not give evaluators the administrator password.

For a local Windows trial in an already installed environment, open PowerShell in the extracted folder containing `app.py`. Use a temporary password unrelated to any account. This example sets it only for this process and its children. Stop the server with Ctrl+C when finished.

```powershell
$trial = Read-Host "Temporary settings password" -AsSecureString
try {
    $env:GPC_ADMIN_PASSWORD = [System.Net.NetworkCredential]::new('', $trial).Password
    .\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
} finally {
    Remove-Item -LiteralPath Env:GPC_ADMIN_PASSWORD -ErrorAction SilentlyContinue
    $trial.Dispose()
}
```

For an approved hosted trial, a private Streamlit secret named `gpc_admin_password` is supported. The environment variable takes precedence. Keep secrets outside Git. The hosting service controls who can access the app.

Open **Admin settings** before uploading. Enter the password, choose 3, 5, 7 or 9 positions and verify each description. Changing scale resets labels. Enable elapsed review time only after disclosure and agreement. Timing must be selected before loading the workbook. Scale and labels lock after a confirmed score or restoration. An unlocked tab remains unlocked after closing a workbook. Close it before handing the computer over.

A restored review carries its timing status. Changed scales or labels can require administrator intervention. Verify the protocol in an evaluator-like fresh tab before promising customized settings to remote evaluators.

## 4. Give the evaluator a short brief

Provide local startup instructions or an approved app link, the full unchanged input workbook, [quick start](Quick_Start.pdf), evaluation criteria, timing policy, deadline, contact and private return channel. State whether accuracy, fluency or overall preference should guide decisions. Explain that an equally poor pair can be a tie. Tell evaluators to avoid reading workbook columns before scoring. Record a pseudonymous assignment ID privately.

The app randomly assigns sides independently per segment. Equal numbers on each side are not guaranteed. An assignment stays stable within a review. The app conceals input order only during on-screen comparison. The workbook and decodable progress data can disclose assignments. Never include confidential material on an unapproved host. A hosted session transfers workbooks and checkpoints to the server. Review the host’s access and retention policies before uploading.

## 5. Recover and reconcile results

Require both final files from one active copy. Check the shared review ID and content version, then verify the input fingerprint, ordered IDs, original texts, scores and comments against the same assignment. Names alone cannot identify divergent histories. A new tab cannot know which file is newest. Do not merge or overwrite conflicting results. Retain originals and resolve discrepancies privately.

| Observation | Interpretation |
|---|---|
| Negative E | Input Translation 1 preferred |
| Positive E | Input Translation 2 preferred |
| Zero E | Explicit tie, both translation cells peach |
| Green fill | Preferred translation, darker for an absolute score above 1 |
| F | Literal optional comment. A and B mean screen positions. |

Keep the matching final JSON to recover which side was A or B. GPC already reverses screen randomization. Never reverse it a second time when reading E. In JSON, `orders[id] = true` puts Translation 1 on the left. If false, A is Translation 2 and B is Translation 1. For example, a displayed −1 with Translation 2 on the left becomes +1 in E. If an organizer also swapped workbook columns privately, undo just that separate swap for analysis.

## 6. Interpret the progress file

GPC/4 stores a current snapshot. Its checksum detects accidental damage. Compression provides neither confidentiality nor authentication. Protect JSON like the workbook. Preserve the original files and the application version used.

For technical inspection, use the matching `gpc_progress.py` reader with a review created from the exact input. The JSON envelope contains `format`, `checksum` and Base64-encoded, zlib-compressed `data`. The checksum covers the uncompressed UTF-8 JSON bytes. Validate before using a snapshot. GPC/3 import preserves existing scores and labels, leaves comments empty and marks historical time unavailable. Older formats lack visit data.

Classify each row using the saved score, visit status and exact string equality. A missing score differs from zero. Distinguish unvisited, viewed but unscored, identical tie, different-text tie, identical nonzero and different-text nonzero. Review identical nonzero flags privately without automatically deleting or changing judgments. A displayed pair does not establish that the evaluator read it.

Score revision counts new or changed judgments. Content version also counts comment-only edits. Visits and time can change without a version change. The checkpoint records the current state without a full edit history. A download request resets the reminder interval even if the user cancels the browser save.

Elapsed review time starts with the first visible comparison and includes unpaused idle time. Pause hides the pair. Restoring a running checkpoint starts paused and excludes the offline interval. Unsaved intervals can be lost. First completion freezes elapsed seconds, excluding later edits. Missing or disabled timing is unavailable, not zero. Use this descriptive measure cautiously.
