# Kairos News side comparison — 2026-11-15

User requested adding Kairos news-driven seven-bin forecasts, mapping flat to
abstention and the other ranges to up/down. Current official News documentation
(https://dmind.ai/docs/kairos/api-reference/news) describes ordinary `/v1/systemone`
choice requests, not a separate specialized endpoint/profile. This arm therefore
uses `DMIND/Kairos`, `task_profile=general`, and `return_distribution` with seven
explicit criteria. It must not be labeled a specialized `news_return` model.

The exact original Phase 8d frozen state is copied; news_text and target_asset
expose the same selected articles and symbol in the official news format. No
new news selection, external search, later indicators, or historical paid replay.
Thus comparison changes the question/output/decision rule, not the information.
Original input hash, news ID, request/hash, provider response, times and all seven
probabilities are retained in a separate immutable ledger. Original four-engine
sources, predictions, evaluator and contract are untouched.

Ranges in percent: r < -0.6; [-0.6,-0.3); [-0.3,-0.15]; (-0.15,+0.15);
[+0.15,+0.3]; (+0.3,+0.6]; r > +0.6. Sum bins 0–2 for falling and 4–6
for rising; bin 3 is flat. Select a side only when its sum strictly exceeds both
others (numerical ties within 1e-12 abstain); otherwise abstain. Do not use the
single most likely bin or renormalize away flat. No fabricated binary p_up,
binary Brier or binary LogLoss. Seven-bin Brier/LogLoss are separate diagnostics.

Side worker observes only live source events received after its initial start.
It reads the original persisted input before or during original dispatch and
has its own once-only durable reservation. Starts <= receipt+60s, completion
<= receipt+120s; no retries, including uncertain crashes. Four worker slots;
no late catchup. Max 200 extra calls/day, 6000/rolling30d. Kairos cost remains
unknown under existing user authorization. One additional call per event.

Evaluation is automatic at target+20s with the same reference quote and fixed
receipt+4h target; bounded exit quotes <=15s. Own entry after own response,
$1000 fixed notional, observed spread + 5bp fee + 5bp slip each side. Shorts are
synthetic. No exchange orders. Missing prices are not fabricated/backfilled.

Dashboard keeps original four-engine metrics and adds a five-way common-event
comparison only when all five calls/outcomes exist, original input/news IDs and
reference/exit quote IDs match. Direction accuracy excludes abstention. All
paired events and per-engine nonoverlapping paper positions are shown separately.
Full event/failure coverage remains in the side report, not silently omitted.

Runtime `/opt/btc-phase8d-news`, separate `data/news.sqlite3`, service
`btc-phase8d-news.service`. Original archive read via mode=ro/query_only. WAL
sidecar directories need service write access just as in the approved 8d repair.
Credential is read from the existing server-only environment; never copied.

Deployment: 40 local tests passed (8 sidecar + 32 archive), and 8 sidecar tests
passed with the production Python environment. Current-data connectivity call
returned all seven valid probabilities in 2.19s and is stored separately as
connectivity-validation.json, excluded from scores. Service and public five-way
comparison verified healthy; started epoch 1794715218.5981698.
No new live sidecar events had arrived at deployment verification.
