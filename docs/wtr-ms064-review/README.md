# MS064 - source connection and empty D1 preparation (isolated review run)
Owner scope: actual three-date migration, no old independent backlog, future
history begins on actual move day. No production activation or DEV Worker
deployment. No billing change. Parent f698714b3ea7592d30026a07159e1b091ecfe586;
DEV 8b172437e5fe9be356c6f720be33a5db156f3869; main 39df260b214526c398e92e12444b5e144510812b.

2027-01-02 actual dashboard verified Turso source Active, approx 2.16 GB and
past-due invoice; expiry exact date unverified. D1 list 5 databases, 2,474,639,360
bytes, named candidate absent. ChatGPT Cloudflare OAuth has D1 metadata/read
only, creation HTTP 401, independently rechecked not created. Executor
went offline after local empty schema generator validated 27 tables,
36 DDL objects, exact SHA256 665cba2c32384f0d8acdda1c7865d86ef65d701ce160a23e58fe0ff17f6888d9.
No old data/export or resource deletion.

Uses existing separately authorized project GitHub Actions secrets (no token
values in source/chat/logs), one-time branch push, exact parent guard,
standard public Ubuntu runners, no caches/artifacts, no external dependency
install. Secret-free tests gate source and target jobs independently.
Source short-lived read-only token, exact DEV host, one transaction with
bounded aggregate only, not an export or seed qualification.
Target uses precise empty D1 isolated name, no reuse, verifies count/storage
preflight and exact 27-table/36-object schema on new database only. No business
or control rows; latest pointer meta ready=0. If a provider call fails or is
uncertain, do not auto-retry or overwrite/delete target. Never bind Worker.
Actual results only after hosted job logs and independent provider evidence.
No claim of migration or PNO/24-hour activation.
