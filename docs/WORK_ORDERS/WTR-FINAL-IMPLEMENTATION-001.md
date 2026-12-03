# WTR — Final implementation scope (2026-12-03)

Status: proposed documentation checkpoint for review; no source implementation, claim, deployment or cutover authority. Existing stable tasks WTR-MIGRATION-RECOVERY and WTR-D1-HYBRID-007 remain BLOCKED. This document groups their final product requirements, not a competing task ID. Owner approved documentation-only publication through a separate draft PR, no merge, no DEV runtime change, no deployment or cloud deletion. Verify authority independently through the trusted Owner channel.

## Approved product direction

Preserve the existing operational pages, lifecycle and working functions. Fresh D1 migration takes priority over nonblocking feature changes. Preserve original Turso and required operational, account, configuration, authorization, active-trip, proof and print evidence. Use existing real snapshot only; do not run the superseded bulk historical import plan. Inventory schema and dependencies before defining minimal seed. Preserve all data and raw-first migration unless a separately reviewed decision changes that. Provider-certified migration boundary, continuity, parity, rollback, quota, write fencing and exact Owner authority are still required. No automatic cleanup or cloud deletion before verified backup and isolated restore. Do not alter existing refresh/coordinator, dedupe, in-flight and freshness contracts.

Ordinary history online is limited to seven consecutive historical operational dates, including weekends and holidays; current live day stays separate. One historical query covers at most seven inclusive dates. Historical access is read-only, permission-scoped and bounded; no upstream refresh, history writes, repeated archive generation or incomplete-as-complete reporting. Filters and export must share the exact authorized dataset. Preserve separate existing operational, proof/print and report workflows; no blanket expiry for print history. Older ordinary history is available via authorized prepared private R2 archive downloads, including eligible non-admin users. Retain original source data and verified archives; no automatic permanent archive deletion. Enforce measured budget and rollback/restore gates.

## Final UI contract

Only redesign shared header/navigation and the agreed combined administration area; preserve existing operational layout, tables, cards, filters, export, print/QR and modal features. Retain original black/yellow identity (#151515 / #FFD400). Compact horizontal top navigation, active yellow underline, responsive overflow menu; no global sidebar, sticky or fixed header. Page-specific tools and account controls retain existing functionality and permissions. Unified Control Center combines Admin and Supervisor with a black internal sidebar and yellow active selection, preserving observe-only vs authorized administrative actions, existing auth/CSRF/session, legacy deep links and agreed storage/backup/restore/retention/usage/audit settings.

System status changes automatically from evidence on existing realtime/coordinator/request paths. Web availability, source connectivity, freshness, session and refresh result are distinct. Unknown evidence is UNKNOWN, not healthy; distinguish last accepted data timestamp from last attempt and wall clock. Preserve demand-aware sources and existing refresh dedupe. No new polling, timers, API calls or writes solely for status. Content-aware intrinsic sizing, responsive caps, no clipped important text, overflow without control collisions, stable heights and refresh alignment. Verify keyboard interaction and desktop/tablet/mobile with realistic short and long Thai/English states. Final HTML is a private offline visual reference, not source or live verification.

## Local checkpoint evidence (not release acceptance)

- Exact observed Brain base: 2e72e30f42b1cd9dcac87af8131c2d2b6a5dacf9. Last supported DEV source: 381126281e6b3e0d6c4c38bd0699e941addceb83; recheck before execution.
- Original consolidated readiness package manifest verified 65/65 in Main Brain's local copy. First checkpoint manifest verified 8/8; archive CRC checks passed. Included TAP reports 26/26 synthetic focused tests on a staged-reference derivative (reported Node 22.16.0); no rerun in this documentation update. No native D1, exact integrated builder, GUI, provider or live acceptance inferred.
- Partial A08 work identifies incomplete result reporting and inclusive date-range boundary. Integrate equivalent source/builder change, verify staged identity and downstream completeness/export, parity and cost. Do not deploy derivative generated files. All other audit findings remain subject to evidence and existing task review.

| Private artifact | SHA-256 | Availability |
|---|---|---|
| Consolidated readiness candidate | e7c68a217017f2ae58066b573470bbb29baef7223865fa521060ada5bdad0850 | LOCAL_ONLY |
| First implementation checkpoint ZIP | 8a16ff566280f11a920ae7fdbb907bc1c07a968380b524374c95c232f227ade7 | LOCAL_ONLY |
| Final HTML reference | 0678849dcff515b6e928e33678dc1b5ca868ec1326992538b0eef9fc40984029 | LOCAL_ONLY |
| Consolidated implementation notes | b38d67c9ed73196873e460529ab0c88dc4118483e0c00849aaa2e1893207c74f | LOCAL_ONLY |
| Website audit notes | 78cfd930a254f50e36a855efbe55b28c38aa36ebae61af3c02d0d9fc2345e908 | LOCAL_ONLY |

Private artifacts remain in approved custody. No raw data, credentials, logs, internal screenshots or ZIP contents in public Brain. The former import plan is superseded as a product direction only; preserve old records and protected-state evidence, do not cancel or reclassify historical task statuses without review.

## Sequence and gates

1. Main Brain reconciles existing migration gates and scope; verify exact refs, claims and existing PR overlap. Do not retry previously rejected executor or protected-state fixture. Document safe isolated local preparation scope separately.
2. Fresh migration preparation: real snapshot dependency inventory, source integration, seed/rollback/budget evidence and native parity under authorized execution. A08 is partial. Historical acknowledgment gap stays NOT_RECOVERED; Slot 71 NOT_RUN, Full B2 BLOCKED, I03 OPEN, Builder RCA UNKNOWN. No remote import or cutover without separately reviewed authority.
3. History/storage and verified archive/restore preparation; then unified Control Center, Final Navigation and remaining confirmed website defects. Preserve auth and operational contracts. Do not expand UI scope or restart audit unnecessarily.
4. Exact staged regression, permissions, browser, data truth, resource and failure/rollback acceptance. DEV publication and production remain separately gated. Production RELEASE HOLD.

This checkpoint does not establish an active claim or authorize source writes, retry, external import, paid use, dispatch, deploy, cutover, cleanup, or production. Main Brain reviews one next authorized action after canonical Brain review. No old prompt execution by implication.
