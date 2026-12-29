# Graded Pairwise Comparison (GPC)

**[Launch GPC in your browser](https://graded-pairwise-comparison.streamlit.app/)** · [Demo workbook](examples/GPC_demo_EN-RU.xlsx) · [Quick start (PDF)](docs/Quick_Start.pdf)

No account or installation is required for the public demo. Use only the sample or other nonconfidential material.

Compare two translations of the same source, record how strongly you prefer one and add a comment when the score needs an explanation. GPC runs in your browser. The English–Russian workbook is just an example. You can use other language pairs.

**Yuri Balashov · Linguistic Consultant**  
Version 1.0.0 · Python 3.12 · Streamlit · [MIT License](LICENSE)

## Try GPC

1. [Open the public demo](https://graded-pairwise-comparison.streamlit.app/), [run GPC locally](#run-locally) or use the link provided by your organizer. Click **Download demo workbook** for [six synthetic examples](examples/GPC_demo_EN-RU.xlsx). You can try the controls without knowing Russian.
2. Upload the unchanged file under **Choose Excel workbook**. On the five-point scale, move left for A or right for B. One step means better and two mean much better. Leave the slider at zero if you have no preference.
3. Click **Record judgment** even for zero, then **Next**. A centered slider alone leaves a new pair unscored. In the example, ID 102 has identical translations. Try recording a tie there.
4. Choose **Download progress JSON** before leaving. Verify that the file was saved. There is no autosave. To resume, upload the exact original workbook, select the latest matching JSON in the sidebar before scoring and confirm **Restore this review**.
5. After scoring every row, download both the completed XLSX and final progress JSON. Check that their filenames share the same review ID and content version. Download both again after any edit. Return them privately as instructed.

See the [one-page quick start](docs/Quick_Start.pdf) and [evaluator guide](docs/Evaluator_Guide.md) for navigation, comments and recovery.

## Why the sign can change

In ID 104, the last bus leaves at 18:40 **even on Sundays**. Translation 1 says “except Sunday.” Translation 2 preserves the Sunday service. Find the translation that keeps the original meaning, whichever side it appears on.

The app assigns A and B randomly for each row and keeps them fixed within a review. If Translation 2 appears on the left, moving one step left gives −1 on screen and +1 in Excel. If it appears on the right, moving one step right gives +1 in both places. Excel always uses the input columns. Negative favors Translation 1, positive favors Translation 2 and zero records a tie. Comments refer to A and B as displayed. Keep the matching final JSON to recover the displayed sides.

## Privacy and interpretation

On a public demo use the sample or other nonconfidential material only. A hosted app sends uploaded workbooks and checkpoints to its server. When you run the app locally on loopback, that server runs on your computer. Protect the original file, comments, progress and results.

The screen hides input order during scoring. The workbook can reveal it, and the progress file can be decoded. This limits blinding. A preference is relative. Even the preferred translation may need substantial work.

## Run locally

With Python 3.12 installed, extract the GPC files to a new folder. Open a terminal in the folder containing `app.py`. On Windows PowerShell run the three lines below in order.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

On macOS or Linux use the following commands.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1
```

Open the local URL printed in the terminal if necessary. The loopback address `127.0.0.1` limits access to this computer. Keep the terminal open. Download your work before stopping the server with Ctrl+C.

## Organizing a review

The default scale has five positions and timing is off. See the [administrator guide](docs/Administrator_Guide.md) for workbook preparation, optional settings, timing disclosure and interpretation. [SHA256SUMS.txt](SHA256SUMS.txt) lists the package files except itself.

## License

The [MIT License](LICENSE) covers the original GPC code, documentation and synthetic example workbook. It permits commercial reuse subject to the license terms. The [embedded fonts](docs/FONT_NOTICES.txt) and separately installed dependencies retain their own licenses. You control which materials you upload and are responsible for having permission to use them.

## Acknowledgments

Rex VanHorn’s [HERMeS](https://aclanthology.org/2026.eamt-2.8/) (2026) provided important precedents for GPC, including Streamlit, randomized display, spreadsheet exchange and portable checkpoints.

Astra 6.3 provided extensive assistance with code generation, debugging, test design and execution, background research, positioning and feature documentation. Yuri Balashov takes responsibility for the final product and documentation.
