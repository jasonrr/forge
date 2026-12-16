# Home refreshes missed events and lets recovery finish

Diagnosis for #640: an EventSource reconnect establishes a new server baseline, but live.js only refreshes on changed. Reuse swap() after every open except the first; preserve its busy-field protection and fetch coalescing.

Diagnosis for #656: both Home's recovery exec and native Herdr exec stop after 600 seconds. Increasing the timeout cannot work for native Home. Add recover --background for the launch-failed case only. Acquire the existing run and tick locks without waiting, then fork the recovery under those locks. The child retains the locks, detaches its session and standard streams, and runs the same recovery/error handling. The parent returns promptly. Keep output in the existing data-dir logs and progress/failure in the existing run record. No new state or service. Repeated taps are refused by the inherited locks rather than queued. CLI recover without the option keeps its existing behavior.

Home requests background recovery and says the launch is being tried again, rather than claiming it already succeeded. Both Home instruction files describe the asynchronous outcome. The existing launch-failed state contract stays intact.

## Deviations

- T1 commit 4d20b51c — deviation: none — not fixed: none
- T2 commit e6d58966 — deviation: none — not fixed: none
