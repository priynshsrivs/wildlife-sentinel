# A Digital Twin Software Framework for Simulating Multimodal Anti-Poaching Surveillance and Fault-Tolerant Edge Middleware

Priyansh Srivastava (25BCE2227), Abhinav Kumar Singh (25BCE2258), Shorya Shekhar (25BCE2226), Saral Moda (25BBS0037), Ayushi Kumari (25BDS0120), and Dr. Sivakumar V (Supervisor)

School of Computer Science and Engineering (SCOPE), Vellore Institute of Technology (VIT), Vellore, Tamil Nadu, India.
Under the supervision of Dr. Sivakumar V.

**Abstract.** Wildlife surveillance software must combine heterogeneous observations without confusing sensor failure, delayed delivery, and benign activity. Testing these interactions only after hardware procurement makes integration faults expensive to isolate. We present Wildlife Sentinel as a software-in-the-loop digital twin prototype for validating multimodal policies, local persistence, and incident delivery before edge deployment. The framework separates synthetic observation producers, inference interfaces, ordinal fusion rules, SQLite repositories, authenticated FastAPI endpoints, and a React spatial dashboard. A companion harness exercises these boundaries without physical sensors or external dispatch. In a seeded geometric simulation, a bounded least-squares reference achieved 0.472 m mean localization error across 100 sources with 1 ms independent timestamp jitter. Eight concurrent asynchronous callers issued 2,000 insertion attempts; all 1,000 unique records were recovered with exact payload equality after clean reopening. Local in-process telemetry tests measured P95 response times of 10.40 ms and 202.31 ms at concurrency levels one and eight, respectively. The eight-caller maximum reached 556.84 ms. A separate WebSocket test acknowledged all 30 notifications, with 9.17 ms P95 time to test-client receipt. These results validate selected software contracts, not field acoustics, power-loss durability, or browser rendering latency. We document integration boundaries and reproducible tests for extending this baseline to physical edge platforms.

**Index Terms**—Digital twin prototype, software-in-the-loop, multimodal fusion, FastAPI, SQLite, WebSockets.

## I. INTRODUCTION

Wildlife monitoring combines uncertain observations with operational decisions. Conservation machine learning spans image acquisition, labeling, and ecological interpretation [1]. A detector score alone does not establish an incident, and a successful HTTP response does not prove that an operator saw it. These distinctions become harder to inspect when model execution, persistence, and notification logic share one untested path.

Software-in-the-loop (SITL) testing exposes such boundaries before hardware procurement. Digital twin reference architectures emphasize model, data, protocol, and visualization services [2, 3]. Prototype approaches can replace physical interfaces with emulators while retaining software contracts [4]. We adopt that narrower interpretation: a predeployment digital twin prototype, not a synchronized replica of an operating forest installation.

Wildlife Sentinel combines an application baseline with an isolated SITL harness. The contribution is reproducible testing across modality pairing, localization, persistence, API load, and notification contracts. It is not a new detector or protocol; failures and unverified integration paths remain explicit.

## II. RELATED WORK AND TAXONOMY

### A. Software Simulation for IoT

Digital twin concept and IoT reference studies separate representations, services, and lifecycle concerns [5, 6]. Semi-physical industrial testing and spacecraft software emulation demonstrate how controlled scenarios expose software faults [7, 8]; broader reviews identify validation and implementation challenges [9, 10]. Agricultural twins supply a useful environmental-domain analogy [11]. Semantic event/state architectures and data-oriented treatments emphasize explicit contracts [12, 13]. Requirement-driven and supply-chain architectures further show that a twin must be scoped to a task [14, 15]. Surveys of security, industrial tools, networks, federated systems, and enabling technologies organize the remaining design space [16, 17, 18, 19, 20].

### B. Fault-Tolerant Edge Middleware

Fog failover, microservices/serverless twins, and edge service sharing address availability and service boundaries [21, 22, 23]. TinyML deployment and energy-aware transmission add versioning and backlog concerns [24, 25, 26]. Secure checkpoints, memory protection, and idempotent execution concern interrupted computation [27, 28, 29]; they are distinct from network loss. Edge surveys connect these concerns to distributed execution [30, 31, 32]. Authentication, delay-tolerant networking, fault-aware routing, and remote data collection provide complementary delivery mechanisms [33, 34, 35, 36, 37]. Synchronization and multihop studies constrain future link emulation [38, 39], while forensic architectures motivate evidence provenance [40, 41].

### C. Multimodal Data Fusion Frameworks

Edge camera classification, confidence calibration, visitor monitoring, and acquisition-dependent detection establish distinct interface requirements [42, 43, 44, 45, 46]. Bioacoustic reviews and forest gunshot detection motivate a separate audio path [47, 48, 49]. Drone, distributed-array, and asynchronous-calibration studies show why source coordinates need their own validation contract [50, 51, 52]. Cross-domain fusion examples inform interfaces, not anti-poaching accuracy [53, 54].

**TABLE I. REPRESENTATIVE SOFTWARE ARCHITECTURES**

| Study | Architecture / engine | Parameter / limitation |
| --- | --- | --- |
| Tao et al. [2] | makeTwin platform; shop-floor application | Ten core functions; not a wildlife SITL benchmark |
| Barbie et al. [4] | ARCHES PiCar-X; ROS / Docker / emulators | Virtualized interfaces; robot-specific contracts |
| Bellavista et al. [22] | Microservices and serverless twins | Cloud/edge variants; workload-specific timing |
| Teixeira et al. [36] | FloatingBlue; DTN / BLE field system | Data mules; not a software-only simulator |
| Wang et al. [52] | Joint array / timing calibration | Clock and geometry assumptions; no incident API |
| Surbatovich et al. [29] | Typed intermittent execution | Idempotence; not queue-delivery verification |

The companion matrix covers 54 peer-reviewed sources: 53 journal articles and one conference-proceedings article. All were published during 2022–2026, within the five-year window ending 5 October 2026. Selection is targeted, not a systematic meta-analysis. The comparison identifies transferable software concerns; it does not claim that existing IoT or surveillance systems universally lack these capabilities.

## III. RESEARCH GAPS AND OBJECTIVES

**G1—Unified replay:** this project lacks one validated environment that independently schedules optical and acoustic observations and checks their association. Twin and fusion studies motivate explicit interfaces [2, 4, 53, 54]. **G2—Offline recovery:** queue recovery, retries, and application acceptance are not established by route-level success [34, 36, 29].

**G3—Test isolation:** inference startup and API lifecycle coupling make deterministic tests harder [3, 22, 23]. **G4—Realtime observability:** the project needs measurable WebSocket receipt and spatial-state updates, rather than assuming that publication implies display [6, 12]. **G5—Contextual policy:** heterogeneous confidence and failure states require testable fusion rules before dispatch [43, 47, 31]. These are project-level integration gaps, not universal absence claims.

**O1 (G1, G3):** implement independent Python vision/audio producers and verify pairing of 200 observations into 100 events. **O2 (G1, G5):** achieve simulated mean localization error <0.5 m for the defined 100-source, 1 ms jitter case. **O3 (G2, G3):** recover 100% of 1,000 unique records after 2,000 asynchronous insertions and clean reopening. **O4 (G4, G5):** integrate FastAPI WebSockets with React spatial state and target <500 ms API response latency; report percentiles, maximum, and separate browser timing.

## IV. PROPOSED SOFTWARE ARCHITECTURE

### A. Scope, Boundaries, and Message Flow

Simulator producers → inference/risk adapters → fusion → local queue → FastAPI WebSockets → React dashboard. Queue integration remains a separately tested adapter.

The application baseline is revision 9d2be76 [55]. The SITL harness adds experiments around existing modules without changing production behavior. The target flow is simulator scripts, local inference adapters, fusion policy, persistent queue, FastAPI notification, and React display. Individual boundaries are exercised separately; the standalone queue is not yet an automatic transport adapter in the application.

Each observation carries a source identity, modality, observation time, confidence, and model version. Scenario identity belongs in the test envelope, not in an unsupported production field. The harness matches synthetic modalities by scenario key, avoiding an accidental reliance on producer arrival order. Real deployments will need an explicit event-time association policy, bounded lateness, and a recorded outcome when one modality is absent.

### B. Simulator and Inference Adapters

The repository stream_simulator replays local images through the paired pipeline with demo mode enabled; the pipeline can also supply test.wav. Demo mode suppresses persistent incidents and external dispatch. There is no standalone audio_simulator module in the inspected revision. The companion harness instead implements two independent asynchronous producers of synthetic risk records and feeds the existing fusion function.

Fixture replay and contract simulation answer different questions. Local image/audio fixtures can exercise model interfaces when weights are configured. Synthetic risk records exercise orchestration without model loading and cannot measure classification accuracy. An adapter should retain the same schema in both modes, expose explicit unavailable/error states, and record whether an output came from a model, a fixture, or a controlled stub.

### C. Heuristic Fusion and Scenario States

The existing ordinal fusion policy promotes two confident HIGH inputs to CRITICAL. A confident HIGH or CRITICAL input is retained when the other modality fails; missing evidence does not automatically become LOW. Two verified empty LOW observations remain LOW. The harness generates 50 high/high pairs and 50 low/low pairs, checking the resulting categories without interpreting them as measured false-positive rates.

Scenarios progress through creation, emission, pairing or timeout, fusion, and submission, retaining reasons and versions. The separate compute governor suggests cadence without proving deployed scheduling. Authorization and criminal intent remain external operational judgments.

### D. Queue, Repository, and Recovery Contracts

The independent DelayTolerantQueue uses a unique item identifier with insert-or-ignore behavior. SQLite writes remain synchronous; the harness dispatches them from asynchronous callers through worker threads and limits concurrency to eight. After all writes complete, it reconstructs the queue object and compares every recovered identifier and payload with the expected set. This tests clean reopening, not abrupt restart recovery.

The standalone queue uses DELETE journal mode in the measured run. The backend incident repository separately enables WAL and serializes writes with BEGIN IMMEDIATE. These components must not be conflated. WAL supports concurrent readers and writers but does not eliminate durability settings, checkpoint management, or storage failure [56]. Delivery acknowledgement should follow durable acceptance, and retries must preserve the original event identity.

A future bridge should maintain pending, in-flight, acknowledged, and quarantined states. Retryable transport failures return an item to pending with a bounded backoff; invalid payloads move to quarantine with a reason. Acknowledged records remain available for reconciliation before retention expires. These bridge transitions are proposed contracts, not measured features of the current queue utility.

### E. FastAPI and WebSocket Delivery

The telemetry route validates registered camera identities, finite coordinates, risk categories, detection bounds, and confidence consistency before ingestion. Blocking repository work runs outside the event loop. API authentication separates viewer, operator, and administrator actions. Tests use isolated credentials and temporary storage; no external notification worker or live camera task starts.

A client obtains a short-lived one-use ticket before connecting to /ws/alerts. The connection manager adds an event ID to each notification and tracks an acknowledgement [57]. Its current acknowledgement means that at least one participating client responded. It does not prove receipt by every client or successful rendering. Slow or disconnected clients must not cause an accepted incident to vanish from persistent storage.

### F. React Spatial State

The React client handles NEW_ALERT and UPDATE_ALERT messages, merges incident state, and reconnects after disconnection. Spatial components consume the resulting alert collection. State updates follow the component model [58]. The inspected callback sends ACK before updating React state, so frontend_notified is a transport-level signal rather than evidence that a map marker has painted.

Browser validation must correlate the same event ID across API acceptance, WebSocket receipt, state update, and visible marker. The present experiment stops at a test-client receive timestamp. On reconnect, the client should reconcile from persistent incident records; WebSocket delivery alone is not a durable event log. This distinction prevents a fast local transport test from being presented as complete user-interface validation.

## V. EMPIRICAL EVALUATION AND SIMULATION

### A. Reproducible Experimental Conditions

The experiment ran once on Windows 11 with Python 3.13.5 and 16 logical processors. A temporary database isolated each run from operational data. The existing configured suite had 155 passes and one skipped opt-in real-model check at the reviewed revision. The new scripts record raw result summaries, fixed seeds where applicable, and environment details; they do not invoke physical sensors.

API requests use HTTPX ASGITransport [59] against the application in process. Ten unmeasured warm-up requests precede 200 measured requests at each of two concurrency levels. Timing begins after acquiring the workload semaphore, includes validation and persistence, and excludes waiting for admission. The rate limiter is disabled and neural inference is bypassed. This is a local contract/load experiment, not a production capacity claim.

### B. Bounded Localization Reference

One hundred sources are sampled uniformly by area within a 150 m disk, using seed 20261005. Four virtual receivers lie at the corners of a 200 m square. Ideal arrival times derive from distance at a fixed 343 m/s, then receive independent Gaussian jitter. The layout is a simulated planar region, not a measured forest array or regular source grid.

The SciPy bounded least-squares reference [60] starts at the receiver centroid and constrains each coordinate to −150 to +150 m. It compares predicted and supplied relative arrival times. Solver tolerances are 1e−12. Ground-truth coordinates are used only for error scoring. The reference is a companion experiment, not the active application localizer.

**TABLE II. SIMULATED LOCALIZATION ERROR**

| Timestamp jitter SD | Mean error (m) | P95 error (m) |
| --- | --- | --- |
| 0 ms | <0.000001 | <0.000001 |
| 0.1 ms | 0.047 | 0.109 |
| 1 ms | 0.472 | 1.217 |
| 10 ms | 4.670 | 10.862 |

O2 is met for the specified 1 ms simulated case: the mean rounds to 0.47 m. The P95 is larger, and performance degrades with jitter. No waveform delay extraction, reverberation, canopy attenuation, clock drift, or physical microphone calibration is modeled. The result is not a field localization guarantee.

The existing unbounded grid-search routine produced 2,359.68 m mean error with ideal timestamps in the same broader check. Preserving that failed baseline prevents the successful reference from being misattributed to production code. Integration and geometric regression tests are required before replacing the deployed interface.

### C. Asynchronous Queue Recovery

**TABLE III. LOCAL QUEUE REOPEN EXPERIMENT**

| Measurement | Observed result |
| --- | --- |
| Asynchronous insertion attempts | 2,000 |
| Concurrent callers | 8 |
| Distinct event identifiers | 1,000 |
| Recovered records | 1,000 (100%) |
| Recovered payload equality | Exact match |
| Write phase duration | 7.595 s |
| Queue journal mode | DELETE |
| Failure/recovery model | Clean object reopen |

Each event was submitted twice with an identical payload and idempotency key. No accepted key was missing and no duplicate row appeared after reopening. This result satisfies O3 within its stated scope. Conflicting payloads with the same key, process termination during commit, storage exhaustion, and power interruption were not tested. The experiment did not simulate a 72-hour blackout.

### D. API and Realtime Delivery

**TABLE IV. LOCAL API / WEBSOCKET LATENCY (ms)**

| Path / concurrency | n | Median | P95 | Max |
| --- | --- | --- | --- | --- |
| Telemetry / 1 | 200 | 7.91 | 10.40 | 15.27 |
| Telemetry / 8 | 200 | 49.20 | 202.31 | 556.84 |
| WS receipt / 1 | 30 | 7.64 | 9.17 | 10.31 |

All 400 measured telemetry requests returned HTTP 200 with persisted receipts. The WebSocket test used one connected test client; 30/30 events were received and acknowledged. The API samples had no WebSocket subscriber. Thus the two paths were tested separately and must not be combined into a claimed end-to-end latency.

Both API P95 values were below 500 ms, but the eight-caller maximum exceeded that threshold. O4 is therefore only partially verified: local API performance and notification acknowledgement are measured; React rendering and network transit are not. No universal sub-500 ms service guarantee follows from this run.

### E. Paired-Stream Contract Check

Independent asynchronous producers supplied 200 observations, paired by scenario key into 100 events. The expected 50 CRITICAL and 50 LOW outcomes matched the existing policy. O1 is demonstrated for synthetic risk-record streams. File replay, neural inference, queue forwarding, and browser display remain separate paths; the harness does not claim a single completed end-to-end digital twin.

## VI. SOFTWARE RESILIENCE AND DISCUSSION

The contribution links system requirements to executable checks. Synthetic streams isolate fusion; a bounded reference exposes a faulty localizer; duplicate submissions distinguish incidents from delivery attempts. API timing and acknowledgements identify separate success boundaries. This is an integration and verification contribution, not a claim that SQLite or test harnesses are novel.

The queue result establishes a narrow persistence property: completed writes survived clean reopening in one local run. It does not establish crash consistency, exactly-once distributed processing, a cryptographic chain of custody, or retention under exhausted storage. The independent queue and WAL incident repository need a tested bridge before an offline-first system claim becomes complete.

A useful failure matrix should independently vary missing modalities, stale timestamps, duplicate IDs, conflicting duplicates, malformed coordinates, model exceptions, rejected authentication, unavailable storage, and disconnected subscribers. Record the expected decision, persisted state, and retry outcome for each case. Combining every failure in one scenario would obscure which boundary failed.

Test doubles need explicit provenance. A stubbed HIGH risk record exercises policy but says nothing about detector precision. The 1 ms localization experiment assesses a geometric solver, not gunshot recognition. Warm local ASGI timings omit the TCP stack, reverse proxy, browser, and remote storage. Independent repetitions, cold starts, larger databases, and sustained contention are needed before comparing deployment options.

The React acknowledgement currently precedes state application. A stronger visualization test would acknowledge after observing a rendered incident marker with a matching ID, and would measure receipt-to-render latency separately. Browser reconnection tests should reconcile server state and detect missing updates. The current in-memory acknowledgement manager is not a durable subscription service.

The term digital twin is deliberately qualified. This prototype represents software-facing observations and state transitions before a physical counterpart exists. It does not simulate forest ecology, sensor electronics, battery discharge, or radio propagation. Its value is cheaper and more repeatable integration testing, whose field relevance must later be checked against real observations.

## VII. CONCLUSION AND FUTURE WORK

Wildlife Sentinel establishes a verified software baseline for selected SITL contracts: synthetic modality pairing, bounded geometric localization, clean-reopen recovery, and local API/notification delivery. The 0.472 m mean simulated error and complete recovery of 1,000 unique records support O2 and O3 under explicit test conditions. Tail latency and unmeasured rendering limit O4.

Next work will integrate the reference localizer and queue bridge, add fault injection and browser timing, and retain replayable evidence for every claim. Porting the Python logic to Jetson and Raspberry Pi is a future deployment step. Physical sensors, acoustics, power, and radio behavior will require new validation; they are not established by the present simulation.

## References

1. D. Tuia et al., “Perspectives in machine learning for wildlife conservation,” Nature Communications, vol. 13, no. 1, Art. no. 792, 2022. doi: 10.1038/s41467-022-27980-y. [Source](https://doi.org/10.1038/s41467-022-27980-y)

2. F. TAO et al., “makeTwin: A reference architecture for digital twin software platform,” Chinese Journal of Aeronautics, vol. 37, no. 1, pp. 1-18, 2024. doi: 10.1016/j.cja.2023.05.002. [Source](https://doi.org/10.1016/j.cja.2023.05.002)

3. E. Ferko, A. Bucaioni, M. Behnam, “Architecting Digital Twins,” IEEE Access, vol. 10, pp. 50335-50350, 2022. doi: 10.1109/access.2022.3172964. [Source](https://doi.org/10.1109/access.2022.3172964)

4. A. Barbie, W. Hasselbring, “ARCHES PiCar-X: Software for Digital Twin Research,” Journal of Open Source Software, vol. 9, no. 102, pp. 7179, 2024. doi: 10.21105/joss.07179. [Source](https://doi.org/10.21105/joss.07179)

5. A. L. Hananto et al., “Digital Twin and 3D Digital Twin: Concepts, Applications, and Challenges in Industry 4.0 for Digital Twin,” Computers, vol. 13, no. 4, pp. 100, 2024. doi: 10.3390/computers13040100. [Source](https://doi.org/10.3390/computers13040100)

6. A. Awouda, E. Traini, G. Bruno, P. Chiabert, “IoT-Based Framework for Digital Twins in the Industry 5.0 Era,” Sensors, vol. 24, no. 2, pp. 594, 2024. doi: 10.3390/s24020594. [Source](https://doi.org/10.3390/s24020594)

7. K. Cheng, Q. Wang, D. Yang, Q. Dai, M. Wang, “Digital-Twins-Driven Semi-Physical Simulation for Testing and Evaluation of Industrial Software in a Smart Manufacturing System,” Machines, vol. 10, no. 5, pp. 388, 2022. doi: 10.3390/machines10050388. [Source](https://doi.org/10.3390/machines10050388)

8. A. Colagrossi, S. Silvestrini, A. Brandonisio, M. Lavagna, “A Digital Twin Approach for Spacecraft On-Board Software Development and Testing,” Aerospace, vol. 13, no. 1, pp. 55, 2026. doi: 10.3390/aerospace13010055. [Source](https://doi.org/10.3390/aerospace13010055)

9. D. M. Botín-Sanabria, A. S. Mihaita, R. E. Peimbert-García, M. A. Ramírez-Moreno, R. A. Ramírez-Mendoza, J. d. J. Lozoya-Santos, “Digital Twin Technology Challenges and Applications: A Comprehensive Review,” Remote Sensing, vol. 14, no. 6, pp. 1335, 2022. doi: 10.3390/rs14061335. [Source](https://doi.org/10.3390/rs14061335)

10. Y. K. Liu, S. K. Ong, A. Y. C. Nee, “State-of-the-art survey on digital twin implementations,” Advances in Manufacturing, vol. 10, no. 1, pp. 1-23, 2022. doi: 10.1007/s40436-021-00375-w. [Source](https://doi.org/10.1007/s40436-021-00375-w)

11. A. Nasirahmadi, O. Hensel, “Toward the Next Generation of Digitalization in Agriculture Based on Digital Twin Paradigm,” Sensors, vol. 22, no. 2, pp. 498, 2022. doi: 10.3390/s22020498. [Source](https://doi.org/10.3390/s22020498)

12. C. H. Chen et al., “A Semantic Digital Twin Architecture for Smart Building Structural Health Monitoring: WoT-Driven Interoperability and Event–State Workflow Orchestration,” Electronics, vol. 15, no. 18, pp. 4278, 2026. doi: 10.3390/electronics15184278. [Source](https://doi.org/10.3390/electronics15184278)

13. M. S. Dihan et al., “Digital twin: Data exploration, architecture, implementation and future,” Heliyon, vol. 10, no. 5, Art. no. e26503, 2024. doi: 10.1016/j.heliyon.2024.e26503. [Source](https://doi.org/10.1016/j.heliyon.2024.e26503)

14. C. Nwogu, G. Lugaresi, A. Anagnostou, A. Matta, S. J. Taylor, “Towards a Requirement-driven Digital Twin Architecture,” Procedia CIRP, vol. 107, pp. 758-763, 2022. doi: 10.1016/j.procir.2022.05.058. [Source](https://doi.org/10.1016/j.procir.2022.05.058)

15. L. Wang, T. Deng, Z. J. M. Shen, H. Hu, Y. Qi, “Digital twin-driven smart supply chain,” Frontiers of Engineering Management, vol. 9, no. 1, pp. 56-70, 2022. doi: 10.1007/s42524-021-0186-9. [Source](https://doi.org/10.1007/s42524-021-0186-9)

16. Y. Wang, Z. Su, S. Guo, M. Dai, T. H. Luan, Y. Liu, “A Survey on Digital Twins: Architecture, Enabling Technologies, Security and Privacy, and Future Prospects,” IEEE Internet Things J., vol. 10, no. 17, pp. 14965-14987, 2023. doi: 10.1109/jiot.2023.3263909. [Source](https://doi.org/10.1109/jiot.2023.3263909)

17. H. Xu, J. Wu, Q. Pan, X. Guan, M. Guizani, “A Survey on Digital Twin for Industrial Internet of Things: Applications, Technologies and Tools,” IEEE Commun. Surveys Tuts., vol. 25, no. 4, pp. 2569-2598, 2023. doi: 10.1109/comst.2023.3297395. [Source](https://doi.org/10.1109/comst.2023.3297395)

18. A. Hakiri, A. Gokhale, S. B. Yahia, N. Mellouli, “A comprehensive survey on digital twin for future networks and emerging Internet of Things industry,” Computer Networks, vol. 244, Art. no. 110350, 2024. doi: 10.1016/j.comnet.2024.110350. [Source](https://doi.org/10.1016/j.comnet.2024.110350)

19. S. Jamil, M. Rahman,  Fawad, “A Comprehensive Survey of Digital Twins and Federated Learning for Industrial Internet of Things (IIoT), Internet of Vehicles (IoV) and Internet of Drones (IoD),” Applied System Innovation, vol. 5, no. 3, pp. 56, 2022. doi: 10.3390/asi5030056. [Source](https://doi.org/10.3390/asi5030056)

20. S. Mihai et al., “Digital Twins: A Survey on Enabling Technologies, Challenges, Trends and Future Prospects,” IEEE Commun. Surveys Tuts., vol. 24, no. 4, pp. 2255-2291, 2022. doi: 10.1109/comst.2022.3208773. [Source](https://doi.org/10.1109/comst.2022.3208773)

21. M. H. Naim, J. M. Zain, K. Abd Jalil, “Fault Tolerance Mechanism for Software Application Through Fog Computing as Middleware,” International Journal of Computing and Digital Systems, vol. 12, no. 1, pp. 45-54, 2022. doi: 10.12785/ijcds/120105. [Source](https://doi.org/10.12785/ijcds/120105)

22. P. Bellavista, N. Bicocchi, M. Fogli, C. Giannelli, M. Mamei, M. Picone, “Exploiting microservices and serverless for Digital Twins in the cloud-to-edge continuum,” Future Generation Computer Systems, vol. 157, pp. 275-287, 2024. doi: 10.1016/j.future.2024.03.052. [Source](https://doi.org/10.1016/j.future.2024.03.052)

23. K. Alanezi, S. Mishra, “Utilizing Microservices Architecture for Enhanced Service Sharing in IoT Edge Environments,” IEEE Access, vol. 10, pp. 90034-90044, 2022. doi: 10.1109/access.2022.3200666. [Source](https://doi.org/10.1109/access.2022.3200666)

24. Y. Abadade, A. Temouden, H. Bamoumen, N. Benamar, Y. Chtouki, A. S. Hafid, “A Comprehensive Survey on TinyML,” IEEE Access, vol. 11, pp. 96892-96922, 2023. doi: 10.1109/access.2023.3294111. [Source](https://doi.org/10.1109/access.2023.3294111)

25. B. Sudharsan et al., “OTA-TinyML: Over the Air Deployment of TinyML Models and Execution on IoT Devices,” IEEE Internet Computing, vol. 26, no. 3, pp. 69-78, 2022. doi: 10.1109/mic.2021.3133552. [Source](https://doi.org/10.1109/mic.2021.3133552)

26. J. Konecny, M. Prauzek, M. Borova, “Fuzzy Controlled Wavelet-Based Edge Computing Method for Energy-Harvesting IoT Sensors,” IEEE Internet Things J., vol. 10, no. 21, pp. 18909-18918, 2023. doi: 10.1109/jiot.2023.3292915. [Source](https://doi.org/10.1109/jiot.2023.3292915)

27. A. S. Krishnan, P. Schaumont, “Benchmarking and Configuring Security Levels in Intermittent Computing,” ACM Transactions on Embedded Computing Systems, vol. 21, no. 4, pp. 1-22, 2022. doi: 10.1145/3522748. [Source](https://doi.org/10.1145/3522748)

28. M. Grisafi, M. Ammar, K. S. Yildirim, B. Crispo, “MPI: Memory Protection for Intermittent Computing,” IEEE Trans. Information Forensics and Security, vol. 17, pp. 3597-3610, 2022. doi: 10.1109/tifs.2022.3210866. [Source](https://doi.org/10.1109/tifs.2022.3210866)

29. M. Surbatovich, N. Spargo, L. Jia, B. Lucia, “A Type System for Safe Intermittent Computing,” Proceedings of the ACM on Programming Languages, vol. 7, no. PLDI, pp. 736-760, 2023. doi: 10.1145/3591250. [Source](https://doi.org/10.1145/3591250)

30. X. Kong, Y. Wu, H. Wang, F. Xia, “Edge Computing for Internet of Everything: A Survey,” IEEE Internet Things J., vol. 9, no. 23, pp. 23472-23485, 2022. doi: 10.1109/jiot.2022.3200431. [Source](https://doi.org/10.1109/jiot.2022.3200431)

31. E. Baccour et al., “Pervasive AI for IoT Applications: A Survey on Resource-Efficient Distributed Artificial Intelligence,” IEEE Commun. Surveys Tuts., vol. 24, no. 4, pp. 2366-2418, 2022. doi: 10.1109/comst.2022.3200740. [Source](https://doi.org/10.1109/comst.2022.3200740)

32. M. Lv, E. Xu, “Deep Learning on Energy Harvesting IoT Devices: Survey and Future Challenges,” IEEE Access, vol. 10, pp. 124999-125014, 2022. doi: 10.1109/access.2022.3225092. [Source](https://doi.org/10.1109/access.2022.3225092)

33. S. Szymoniak, “Key Distribution and Authentication Protocols in Wireless Sensor Networks: A Survey,” ACM Comput. Surv., vol. 56, no. 6, pp. 1-31, 2024. doi: 10.1145/3638043. [Source](https://doi.org/10.1145/3638043)

34. G. Koukis, K. Safouri, V. Tsaoussidis, “All about Delay-Tolerant Networking (DTN) Contributions to Future Internet,” Future Internet, vol. 16, no. 4, pp. 129, 2024. doi: 10.3390/fi16040129. [Source](https://doi.org/10.3390/fi16040129)

35. G. Kaur, P. Chanak, “An Intelligent Fault Tolerant Data Routing Scheme for Wireless Sensor Network-Assisted Industrial Internet of Things,” IEEE Trans. Industrial Informatics, vol. 19, no. 4, pp. 5543-5553, 2023. doi: 10.1109/tii.2022.3204560. [Source](https://doi.org/10.1109/tii.2022.3204560)

36. R. C. M. Teixeira et al., “FloatingBlue: A Delay Tolerant Networks-Enabled Internet of Things Architecture for Remote Areas Combining Data Mules and Low Power Communications,” Sensors, vol. 24, no. 19, pp. 6218, 2024. doi: 10.3390/s24196218. [Source](https://doi.org/10.3390/s24196218)

37. M. Ataei Nezhad, H. Barati, A. Barati, “An Authentication-Based Secure Data Aggregation Method in Internet of Things,” Journal of Grid Computing, vol. 20, no. 3, Art. no. 29, 2022. doi: 10.1007/s10723-022-09619-w. [Source](https://doi.org/10.1007/s10723-022-09619-w)

38. L. Chasserat, N. Accettura, P. Berthou, “LoRaSync: Energy efficient synchronization for scalable LoRaWAN,” Transactions on Emerging Telecommunications Technologies, vol. 35, no. 2, Art. no. e4940, 2024. doi: 10.1002/ett.4940. [Source](https://doi.org/10.1002/ett.4940)

39. P. Tian, C. A. Boano, X. Ma, J. Wei, “LoRaHop: Multihop Support for LoRaWAN Uplink and Downlink Messaging,” IEEE Internet Things J., vol. 10, no. 17, pp. 15376-15392, 2023. doi: 10.1109/jiot.2023.3263630. [Source](https://doi.org/10.1109/jiot.2023.3263630)

40. S. Brotsis et al., “Blockchain meets Internet of Things (IoT) forensics: A unified framework for IoT ecosystems,” Internet of Things, vol. 24, Art. no. 100968, 2023. doi: 10.1016/j.iot.2023.100968. [Source](https://doi.org/10.1016/j.iot.2023.100968)

41. D. Rani et al., “A secure digital evidence preservation system for an iot-enabled smart environment using ipfs, blockchain, and smart contracts,” Peer-to-Peer Networking and Applications, vol. 18, no. 2, Art. no. 5, 2025. doi: 10.1007/s12083-024-01855-z. [Source](https://doi.org/10.1007/s12083-024-01855-z)

42. I. Zualkernan, S. Dhou, J. Judas, A. R. Sajun, B. R. Gomez, L. A. Hussain, “An IoT System Using Deep Learning to Classify Camera Trap Images on the Edge,” Computers, vol. 11, no. 1, pp. 13, 2022. doi: 10.3390/computers11010013. [Source](https://doi.org/10.3390/computers11010013)

43. G. Dussert, S. Chamaillé‐Jammes, S. Dray, V. Miele, “Being confident in confidence scores: calibration in deep learning models for camera trap image sequences,” Remote Sens. Ecol. Conserv., vol. 11, no. 1, pp. 88-99, 2025. doi: 10.1002/rse2.412. [Source](https://doi.org/10.1002/rse2.412)

44. V. Mitterwallner et al., “Automated visitor and wildlife monitoring with camera traps and machine learning,” Remote Sens. Ecol. Conserv., vol. 10, no. 2, pp. 236-247, 2024. doi: 10.1002/rse2.367. [Source](https://doi.org/10.1002/rse2.367)

45. S. Leorna, T. Brinkman, “Human vs. machine: Detecting wildlife in camera trap images,” Ecol. Inform., vol. 72, Art. no. 101876, 2022. doi: 10.1016/j.ecoinf.2022.101876. [Source](https://doi.org/10.1016/j.ecoinf.2022.101876)

46. M. Tan et al., “Animal Detection and Classification from Camera Trap Images Using Different Mainstream Object Detection Architectures,” Animals, vol. 12, no. 15, pp. 1976, 2022. doi: 10.3390/ani12151976. [Source](https://doi.org/10.3390/ani12151976)

47. D. Stowell, “Computational bioacoustics with deep learning: a review and roadmap,” PeerJ, vol. 10, Art. no. e13152, 2022. doi: 10.7717/peerj.13152. [Source](https://doi.org/10.7717/peerj.13152)

48. L. K. Katsis et al., “Automated detection of gunshots in tropical forests using convolutional neural networks,” Ecological Indicators, vol. 141, Art. no. 109128, 2022. doi: 10.1016/j.ecolind.2022.109128. [Source](https://doi.org/10.1016/j.ecolind.2022.109128)

49. T. Napier, E. Ahn, S. Allen-Ankins, L. Schwarzkopf, I. Lee, “Advancements in preprocessing, detection and classification techniques for ecoacoustic data: A comprehensive review for large-scale Passive Acoustic Monitoring,” Expert Systems with Applications, vol. 252, Art. no. 124220, 2024. doi: 10.1016/j.eswa.2024.124220. [Source](https://doi.org/10.1016/j.eswa.2024.124220)

50. W. Manamperi, T. D. Abhayapala, J. Zhang, P. N. Samarasinghe, “Drone Audition: Sound Source Localization Using On-Board Microphones,” IEEE/ACM Trans. Audio, Speech, and Language Processing, vol. 30, pp. 508-519, 2022. doi: 10.1109/taslp.2022.3140550. [Source](https://doi.org/10.1109/taslp.2022.3140550)

51. M. Hahmann, E. Fernandez-Grande, H. Gunawan, P. Gerstoft, “Sound source localization using multiple ad hoc distributed microphone arrays,” JASA Express Letters, vol. 2, no. 7, Art. no. 074801, 2022. doi: 10.1121/10.0011811. [Source](https://doi.org/10.1121/10.0011811)

52. J. Wang et al., “SLAM-Based Joint Calibration of Multiple Asynchronous Microphone Arrays and Sound Source Localization,” IEEE Trans. Robotics, vol. 40, pp. 4024-4044, 2024. doi: 10.1109/tro.2024.3410456. [Source](https://doi.org/10.1109/tro.2024.3410456)

53. R. R. Patil, S. Kumar, “Rice-Fusion: A Multimodality Data Fusion Framework for Rice Disease Diagnosis,” IEEE Access, vol. 10, pp. 5207-5222, 2022. doi: 10.1109/access.2022.3140815. [Source](https://doi.org/10.1109/access.2022.3140815)

54. S. Y. Tan, M. Jacoby, H. Saha, A. Florita, G. Henze, S. Sarkar, “Multimodal sensor fusion framework for residential building occupancy detection,” Energy and Buildings, vol. 258, Art. no. 111828, 2022. doi: 10.1016/j.enbuild.2021.111828. [Source](https://doi.org/10.1016/j.enbuild.2021.111828)

55. Wildlife Sentinel contributors, Wildlife Sentinel, source revision 9d2be76b9d3ed78e6a799c19aad742fcd72a50b1, accessed Oct. 5, 2026. [Source](https://github.com/priynshsrivs/wildlife-sentinel/tree/9d2be76b9d3ed78e6a799c19aad742fcd72a50b1)

56. SQLite authors, Write-Ahead Logging, SQLite documentation, accessed Oct. 5, 2026. [Source](https://www.sqlite.org/wal.html)

57. FastAPI authors, WebSockets, FastAPI documentation, accessed Oct. 5, 2026. [Source](https://fastapi.tiangolo.com/advanced/websockets/)

58. React contributors, Managing State, React documentation, accessed Oct. 5, 2026. [Source](https://react.dev/learn/managing-state)

59. HTTPX authors, Transports, HTTPX documentation, accessed Oct. 5, 2026. [Source](https://www.python-httpx.org/advanced/transports/)

60. SciPy contributors, scipy.optimize.least_squares, SciPy documentation, accessed Oct. 5, 2026. [Source](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.least_squares.html)
