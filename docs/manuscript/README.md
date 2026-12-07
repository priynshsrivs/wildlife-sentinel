# Wildlife Sentinel — SITL manuscript package

Prepared 5 October 2026. Title: **A Digital Twin Software Framework for Simulating Multimodal Anti-Poaching Surveillance and Fault-Tolerant Edge Middleware**.

The six-page, two-column PDF presents a software-development study: four pages of text and two of references. The authors have no physical hardware. No hardware, forest deployment, classifier accuracy, or actual blackout result is claimed.

## Contents

- `wildlife_sentinel_manuscript.pdf`: final PDF in the ZIP; workspace copy is in `output/pdf`.
- `wildlife_sentinel_manuscript.tex`: standalone editable IEEEtran source; compiled successfully with the built-in editor.
- `wildlife_sentinel_manuscript.md`: complete editable text and tables.
- `literature_matrix.md`: 54 scholarly sources in the three requested themes.
- `references_verified.json`: DOI bibliographic metadata; `citation_order.json` maps records to manuscript numbers.
- `sitl_validation.py` and `sitl_results.json`: asynchronous queue, synthetic modality pairing, API, and WebSocket experiments.
- `reproduce_software_checks.py` and `software_check_results.json`: earlier geometric experiment and sequential queue check.
- `evidence_and_rubric.md` and `verification.json`: evidence boundaries and artifact checks.

The PDF and LaTeX share manuscript content but are typeset separately. All six PDF pages were visually inspected. LaTeX pagination can vary with the compiler; the supplied PDF is the verified six-page artifact.

## Authors

Priyansh Srivastava (25BCE2227), Abhinav Kumar Singh (25BCE2258), Shorya Shekhar (25BCE2226), Saral Moda (25BBS0037), Ayushi Kumari (25BDS0120), and Dr. Sivakumar V (Supervisor), as requested. Affiliation: School of Computer Science and Engineering (SCOPE), Vellore Institute of Technology (VIT), Vellore, Tamil Nadu, India.

Confirm the supervisor's academic designation, final author agreement, corresponding author, and email addresses before submission. No emails were invented. No submission or remote publication was performed. Neither acceptance, marks, plagiarism scores, nor AI-detector scores can be guaranteed.

## Measured evidence

Repository revision: `9d2be76b9d3ed78e6a799c19aad742fcd72a50b1`. Production code was not changed for this manuscript.

- Existing suite: 155 passed, 1 skipped, 2 deprecation warnings, 16.20 s. The skipped real YAMNet smoke test and mocked tests do not establish detection performance.
- Reference localizer: 0.472 m mean and 1.217 m P95 error at 1 ms independent Gaussian arrival jitter, 100 sources uniformly by area within a 150 m disk, four receivers on a 200 m square, seed 20261005. This bounded SciPy solver is in the experiment only. The production localizer failed the same broader check (ideal mean error 2359.68 m).
- Queue: eight asynchronous callers, synchronous SQLite writes offloaded to threads, 2,000 attempts, 1,000 unique payloads recovered exactly after clean object reopen; 7.595 s. Journal mode DELETE. No process crash, actual outage, storage exhaustion, or power interruption was tested.
- API: 200 warm in-process requests per load, all HTTP 200. Single-caller median/P95/max: 7.91/10.40/15.27 ms. Eight-caller: 49.20/202.31/556.84 ms. Timing excludes admission waiting, TCP, inference, browser rendering, and external networks. Rate limiting was disabled.
- Separate WebSocket test: one test client, 30/30 received and acknowledged, P95 9.17 ms. Receipt is not React paint.
- Synthetic stream test: 200 risk observations paired into 100 cases; expected 50 CRITICAL and 50 LOW outcomes matched. No false-positive rate is inferred.

## Reproduction

Run from the original repository root using its environment:

```powershell
.venv\Scripts\python.exe docs/manuscript/reproduce_software_checks.py
.venv\Scripts\python.exe docs/manuscript/sitl_validation.py
```

The scripts require the repository modules and installed dependencies; the ZIP is an evidence package, not a standalone application. The SITL harness uses temporary stores, local test credentials, synthetic payloads, and a no-op lifespan to avoid production startup workers. Results are written beside the scripts. Timing varies by host and load. The earlier sequential queue result is retained for provenance; the new asynchronous result is the one used in the paper.

The current queue and reference solver still need integration into the transport path. There is no separate production `audio_simulator` module. Independent synthetic producer tasks live in the test harness. The manuscript explicitly distinguishes these boundaries.
