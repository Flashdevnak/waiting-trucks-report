-- WTR MS023B REVIEW ONLY. Do not execute against DEV or Production automatically.
-- First qualify on an authorized copy; index build reads all existing history and adds storage/write cost.
-- On a bounded 7-day online DB, verify exact parity and cost before separately authorized activation.
-- Existing history rows are never rewritten or deleted. Rollback: DROP INDEX each named index.
CREATE INDEX IF NOT EXISTS idx_ms023b_history_business_day_v1
ON ms_route_history(hub, (CASE
  WHEN COALESCE(json_extract(payload_json,'$.attendanceType'),'') LIKE '%ต้นทาง%' THEN
    date(datetime(NULLIF(json_extract(payload_json,'$.actualDepartureAt'),'')), '+7 hours')
  WHEN COALESCE(json_extract(payload_json,'$.attendanceType'),'') LIKE '%ปลายทาง%'
    OR COALESCE(json_extract(payload_json,'$.attendanceType'),'') LIKE '%จุดดรอป%' THEN
    date(datetime(
      CASE
        WHEN datetime(NULLIF(json_extract(payload_json,'$.actualArrivalAt'),'')) IS NOT NULL
         AND datetime(NULLIF(json_extract(payload_json,'$.scheduleTbrArrivalAt'),'')) IS NOT NULL
          THEN CASE
            WHEN julianday(json_extract(payload_json,'$.actualArrivalAt'))
              <= julianday(json_extract(payload_json,'$.scheduleTbrArrivalAt'))
              THEN json_extract(payload_json,'$.actualArrivalAt')
            ELSE json_extract(payload_json,'$.scheduleTbrArrivalAt')
          END
        WHEN datetime(NULLIF(json_extract(payload_json,'$.actualArrivalAt'),'')) IS NOT NULL
          THEN json_extract(payload_json,'$.actualArrivalAt')
        WHEN datetime(NULLIF(json_extract(payload_json,'$.scheduleTbrArrivalAt'),'')) IS NOT NULL
          THEN json_extract(payload_json,'$.scheduleTbrArrivalAt')
        ELSE NULL
      END
    ), '+7 hours')
  ELSE NULL
END), snapshot_at, route_id)
WHERE json_valid(payload_json)=1;
CREATE INDEX IF NOT EXISTS idx_ms023b_history_finish_v1
ON ms_route_history(hub, julianday(CASE WHEN COALESCE(json_extract(payload_json,'$.attendanceType'),'') NOT LIKE '%จุดดร%' AND COALESCE(json_extract(payload_json,'$.attendanceType'),'') LIKE '%ปลายทาง%'
        THEN json_extract(payload_json,'$.unloadingCompletedAt')
        ELSE json_extract(payload_json,'$.actualDepartureAt') END), route_id)
WHERE json_valid(payload_json)=1;
