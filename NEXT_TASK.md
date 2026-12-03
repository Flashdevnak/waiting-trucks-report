# Next task

## Critical path — Migration recovery

[WTR-MIGRATION-RECOVERY](docs/tasks/TASK_INDEX.md#wtr-migration-recovery) is the current priority. The latest checkpoint is [WTR-MIGRATION-RECOVERY-006R4Q](docs/tasks/TASK_INDEX.md#wtr-migration-recovery-006r4q), **BLOCKED at INTERLOCK_RECOVERY_REQUIRED**. The executor reports Linux kernel fixture results of 3 PASS, 3 FAIL and 1 ERROR, and confirms a protected-state incident. The renewal lock pending marker was preserved, ledger counts are 4 / 2 / 2, and the privilege boundary is UNQUALIFIED. Focused Slot 71 NOT_RUN, Full B2 BLOCKED, I03 OPEN, Builder RCA UNKNOWN. [R4Q evidence](docs/EVIDENCE/WTR-012U-CONTINUITY.md#recovery-006r4q)

**Subsequent checkpoint (2026-11-29):** Work reported delivery of the corrected fixture. Codex Cloud reported BLOCKED at isolation preflight (writable Docker socket; package unavailable). Namespace, tmpfs and all seven kernel tests NOT_RUN. No retry. [Post-publication checkpoint](docs/EVIDENCE/WTR-012U-CONTINUITY.md#post-publication-checkpoint)

1. **Main Brain** — Select and review one safe isolated validation route; no new execution authority is implied.
2. **Codex PC** — HOLD / NO RETRY. Preserve marker, ledger and existing work. Actual privilege boundary remains UNQUALIFIED.
3. **Work and Codex Cloud** — HOLD for this migration task. No repeat fixture correction or retry on the rejected Cloud executor. Any new qualification or protected-state recovery requires its own independent review and explicit Owner authorization.

Raw JSON remains the migration default. Preserve read performance and 100% of data. DEV last verified at Version 651, Turso default, D1 bindings zero. HYBRID-007 DEV cutover remains gated. HYBRID-008 and **Production remain on RELEASE HOLD**.

## Backlog and maintenance

1. [WTR-011R](docs/tasks/TASK_INDEX.md#wtr-011r) — Feature backlog. B1 requires authoritative exact occurrence and B2 requires recoverable prior admission. Keep the preservation review and evidence. Wait for new evidence and Owner prioritization.
2. [WTR-012 history maintenance](docs/tasks/RECOVERY_GAPS.md) — Attach verifiable original Work Orders and evidence to existing IDs when they become available.
3. [WTR-013](docs/tasks/TASK_INDEX.md#wtr-013) — Last in the feature and repair backlog. Resume on separate Owner prioritization. Incident evidence remains private. [Issue #125](https://github.com/Flashdevnak/waiting-trucks-report/issues/125)

Check [active claims](docs/tasks/ACTIVE_TASKS.md) and the [registry](docs/tasks/TASK_REGISTRY.json) before taking work.

## Final scope checkpoint (2026-12-03)

Read [final scope and local evidence](docs/WORK_ORDERS/WTR-FINAL-IMPLEMENTATION-001.md). Main Brain reconciles current migration gates and chooses the next separately authorized isolated action. Old bulk-history import direction is not current. No rejected-executor retry, protected-state recovery, source or provider action by implication. The existing BLOCKED states and Production RELEASE HOLD remain.
