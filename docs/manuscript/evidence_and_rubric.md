# Evidence and academic alignment

This revision follows the latest software-only brief. Earlier requested hardware measurements, mathematical derivations, field tests, and hardware performance targets are superseded. Attached rubrics inform academic structure; they are not evidence that any result occurred.

| Requirement | Location / evidence | Scope |
| --- | --- | --- |
| Abstract ≤250 words | 202 words | Background, gap, method, measured software results |
| >50 scholarly sources, >70% recent | 54 scholarly sources; all 2022–2026 | 53 journals plus one proceedings article; six documentation sources excluded |
| Three literature themes | Section II and full companion matrix | Simulation, middleware, multimodal fusion |
| Exactly five gaps | G1–G5, Section III | Scoped design requirements; not universal claims about every prior system |
| Exactly four objectives | O1–O4, Section III | Linked to gaps and checks |
| O1 independent modality streams | 200 synthetic observations, 100 paired cases | Demonstrated for risk-record producers; real media replay remains separate |
| O2 mean localization <0.5 m | Reference mean 0.472 m at 1 ms jitter | Simulation-only comparator; production localizer still fails |
| O3 recovery of 1000 events | 2000 asynchronous attempts, 1000 exact recoveries | Clean object reopen, no forced process failure |
| O4 spatial WebSocket UI and <500 ms API | Existing React/API path; local API and separate WS measurements | Partially verified: eight-caller maximum 556.84 ms; browser paint unmeasured |
| Results tables | Localization, recovery, API/WS tables | Actual saved experiment results |
| Architecture | Section IV and Figure 1 | Explicit distinction between existing paths and missing bridges |
| Discussion and future work | Sections VI–VII | Integration, faults, browser timing, later physical deployment |

The contribution is an executable software verification baseline and evidence-aware integration study, not a new database algorithm, an authenticated ledger, or a fully calibrated physical twin. The standalone queue uses DELETE journaling; the backend incident repository separately enables WAL. React acknowledges receipt before applying state. In-memory acknowledgements do not guarantee durable delivery or rendering.

Review marks depend on the panel and all required deliverables, including presentations, other reviews, and report requirements. A six-page paper alone cannot ensure 100/100. Author emails and the supervisor's academic designation remain to be supplied before final submission.
