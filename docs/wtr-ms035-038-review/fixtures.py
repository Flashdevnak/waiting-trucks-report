"""Synthetic only, no production records, credentials or external data."""
import json
from rehearsal import connect,schema,verify_pointer

TODAY="2026-12-31"
HUB="TEST-A"
OTHER="TEST-B"
def ts(d, h="08:00:00"):
    return f"{d}T{h}.000Z"

def insert(c,t,**fields):
    c.execute("INSERT INTO "+t+"("+",".join(fields)+") VALUES("+",".join("?" for _ in fields)+")",tuple(fields.values()))

def route(c,id,hub=HUB,proof="",actual="",tbr="",estimate="",departure="",estimate_departure="",
          state=2,attendance="ปลายทาง",snapshot=None,rowid=None,current=False,event="FIRST_SEEN", extra=None):
    p={"id":id,"hub":hub,"proofId":proof,"routeName":"Fixture "+id,"attendanceType":attendance,
       "actualArrivalAt":actual,"scheduleTbrArrivalAt":tbr,"estimatedArrivalAt":estimate,
       "actualDepartureAt":departure,"estimatedDepartureAt":estimate_departure,"unloadingState":state,
       "unloadingCompletedAt":"","expectedParcels":4,"enteredParcels":None,"scheduleKitArrivalAt":""}
    if extra:p.update(extra)
    snapshot=snapshot or ts("2026-12-30")
    c.execute("INSERT OR IGNORE INTO ms_route_registry(hub,route_id,first_seen_at) VALUES(?,?,?)",(hub,id,snapshot))
    f=dict(history_id="history-"+str(rowid),route_id=id,hub=hub,event_type=event,snapshot_at=snapshot,
           payload_json=json.dumps(p,ensure_ascii=False,separators=(", ",": ")),synced_by="fixture")
    if rowid is not None:f={"rowid":rowid}|f
    insert(c,"ms_route_history",**f)
    if current:
        insert(c,"ms_routes",id=id,hub=hub,proof_id=proof,route_name=p["routeName"],attendance_type=attendance,
               actual_arrival_at=actual,schedule_tbr_arrival_at=tbr,estimated_arrival_at=estimate,
               actual_departure_at=departure,estimated_departure_at=estimate_departure,unloading_state=state,
               unloading_completed_at="",schedule_kit_arrival_at=p["scheduleKitArrivalAt"],synced_at=snapshot,
               synced_by="fixture")
    return p

def proof_group(c,day,line,proof,hub=HUB,extra_line=False):
    at=ts(day)
    payload={"lineId":line,"proofId":proof,"departureDate":day,"proofState":2}
    # co-resident unrelated line must not automatically root every dependency
    snapshot=[payload]+([{"lineId":"incidental","proofId":"INCIDENTAL","departureDate":day}] if extra_line else [])
    insert(c,"ms_proof_snapshots",hub=hub,business_day=day,source_hash="fixture",total_count=len(snapshot),
           rows_json=json.dumps(snapshot,ensure_ascii=False),checked_at=at,changed_at=at)
    insert(c,"ms_proof_events",id=f"event-{hub}-{day}-{line}",hub=hub,business_day=day,line_id=line,
           proof_id=proof,new_state=2,changed_at=at,snapshot_json=json.dumps(payload))
    insert(c,"ms_proof_print_log",id=f"print-{hub}-{day}-{line}",hub=hub,business_day=day,line_id=line,
           proof_id=proof,printed_at=at)
    insert(c,"ms_proof_seen_v2",hub=hub,business_day=day,line_id=line,first_seen_at=at)
    insert(c,"ms_proof_details_v2",hub=hub,business_day=day,line_id=line,plan_signature="fixture",
           time_tables_json='[{"raw":"unchanged"}]',checked_at=at)
    insert(c,"ms_proof_acknowledgements_v2",hub=hub,business_day=day,line_id=line,alert_key="new",acknowledged_at=at)
    insert(c,"ms_proof_route_meta_v15",hub=hub,business_day=day,line_id=line,fleet_id="fixture-fleet",checked_at=at)
    if extra_line:
        insert(c,"ms_proof_details_v2",hub=hub,business_day=day,line_id="incidental",checked_at=at)
        # unrelated extra line is in immutable snapshot, not in date-root scope

def make_fixture(path=":memory:"):
    c=connect(path);schema(c)
    # Seven historical dates; some intentionally have zero observed trips.
    route(c,"old-before-window",actual=ts("2026-12-20"),tbr=ts("2026-12-20"),snapshot=ts("2026-12-20"),rowid=3)
    route(c,"historic-24",actual=ts("2026-12-24"),tbr=ts("2026-12-24"),snapshot=ts("2026-12-24"),rowid=8)
    route(c,"historic-25",actual=ts("2026-12-25"),tbr=ts("2026-12-25"),snapshot=ts("2026-12-25"),rowid=12)
    route(c,"historic-27",actual=ts("2026-12-27"),tbr=ts("2026-12-27"),snapshot=ts("2026-12-27"),rowid=20)
    route(c,"historic-28",actual=ts("2026-12-28"),tbr=ts("2026-12-28"),snapshot=ts("2026-12-28"),rowid=26)
    route(c,"historic-29",actual=ts("2026-12-29"),tbr=ts("2026-12-29"),snapshot=ts("2026-12-29"),rowid=30)
    # Bangkok 23:00 on 30th -> 01:00 on 31st. Same-time tie on rowid.
    route(c,"cross",proof=" PX ",estimate=ts("2026-12-30","18:00:00"),
          estimate_departure=ts("2026-12-30","16:00:00"),state=0,snapshot=ts("2026-12-30","16:00:00"),rowid=34)
    route(c,"cross",proof="PX",actual=ts("2026-12-30","18:00:00"),tbr=ts("2026-12-30","18:00:00"),
          departure=ts("2026-12-30","16:00:00"),state=1,snapshot=ts("2026-12-30","18:10:00"),rowid=39)
    route(c,"cross",proof="PX",actual=ts("2026-12-30","18:00:00"),tbr=ts("2026-12-30","18:00:00"),
          departure=ts("2026-12-30","16:00:00"),state=2,current=True,snapshot=ts("2026-12-30","18:10:00"),rowid=41,event="UPDATED")
    route(c,"yesterday",actual=ts("2026-12-30","02:00:00"),tbr=ts("2026-12-30","03:00:00"),
          snapshot=ts("2026-12-30","04:00:00"),rowid=50)
    # Arrival authority changes due to late observed TBR; old report asOf remains.
    route(c,"late",actual=ts("2026-12-30","20:00:00"),tbr="",state=1,snapshot=ts("2026-12-30","21:00:00"),rowid=61)
    route(c,"late",actual=ts("2026-12-30","20:00:00"),tbr=ts("2026-12-30","16:30:00"),
          state=2,snapshot=ts("2026-12-31","06:00:00"),rowid=63,event="UPDATED",current=True)
    route(c,"today",actual=ts("2026-12-31","03:00:00"),tbr=ts("2026-12-31","02:00:00"),snapshot=ts("2026-12-31","04:00:00"),rowid=70)
    route(c,"tomorrow",estimate=ts("2027-01-01","01:00:00"),state=0,current=True,
          snapshot=ts("2026-12-31","04:00:00"),rowid=81)
    route(c,"future-far",estimate=ts("2027-01-05"),snapshot=ts("2026-12-31","04:00:00"),rowid=85)
    route(c,"older-open",estimate=ts("2026-12-21"),state=1,current=True,proof="OPEN",snapshot=ts("2026-12-21"),rowid=92)
    route(c,"older-closed",actual=ts("2026-12-22"),tbr=ts("2026-12-22"),state=2,current=True,snapshot=ts("2026-12-22"),rowid=101)
    route(c,"older-unresolved",actual=ts("2026-12-23"),tbr="",state=2,current=True,snapshot=ts("2026-12-23"),rowid=109)
    route(c,"origin",attendance="ต้นทาง",departure=ts("2026-12-30","16:00:00"),estimate=ts("2026-12-31"),
          snapshot=ts("2026-12-30","16:05:00"),rowid=111)
    route(c,"metadata-only",extra={"scheduleKitArrivalAt":ts("2026-12-31")},snapshot=ts("2026-12-25"),rowid=114)
    # another HUB reuses Proof ID; retain as independently scoped old record
    route(c,"other-proof",hub=OTHER,proof="PX",actual=ts("2026-12-20"),tbr=ts("2026-12-20"),snapshot=ts("2026-12-20"),rowid=130)
    proof_group(c,"2026-12-21","old-leg","PX",extra_line=True)
    proof_group(c,"2026-12-23","ambiguous-leg","PX")
    proof_group(c,"2026-12-31","today-leg","PX")
    proof_group(c,"2026-12-20","other-leg","PX",hub=OTHER)
    proof_group(c,"2026-12-20","old-open-leg","OPEN")
    proof_group(c,"2026-12-25","old-unrelated","UNRELATED")
    insert(c,"ms_route_cancellations",hub=HUB,route_id="cross",proof_id="PX",cancelled_at=ts("2026-12-31","07:00:00"),cancelled_by="fixture")
    insert(c,"active_trucks",id="active-old",hub=HUB,arrival_at=ts("2026-12-21"))
    insert(c,"truck_history",history_id="truck-1",id="active-old",hub=HUB,arrival_at=ts("2026-12-21"),
           action_at=ts("2026-12-22"),status="fixture",operator="fixture")
    insert(c,"truck_history",history_id="truck-2",id="retained-old",hub=HUB,arrival_at=ts("2026-12-19"),
           action_at=ts("2026-12-20"),status="fixture",operator="fixture")
    insert(c,"truck_history",history_id="truck-3",id="seed-cross",hub=HUB,arrival_at=ts("2026-12-29"),
           action_at=ts("2026-12-30"),status="fixture",operator="fixture")
    # fake controls: confirm no transfer. Nothing resembles a real credential.
    insert(c,"users",username="fixture",password_hash="SYNTHETIC-NOT-A-CREDENTIAL",role="fixture",
           created_at=ts(TODAY),updated_at=ts(TODAY),updated_by="fixture")
    insert(c,"hub_settings",branch=HUB,category="fixture",setting_key="fixture",updated_at=ts(TODAY),updated_by="fixture")
    insert(c,"audit_log",timestamp=ts(TODAY),action="fixture",operator="fixture")
    insert(c,"ms_connections",hub=HUB,session_cipher="SYNTHETIC",device_cipher="SYNTHETIC",updated_at=ts(TODAY),updated_by="fixture")
    for t in ("ms_preentry_connections","ms_bus_connections","ms_hbi_connections"):
        insert(c,t,hub=HUB,credentials_cipher="SYNTHETIC",updated_at=ts(TODAY),updated_by="fixture")
    insert(c,"ms_pairings",code_hash="SYNTHETIC",hub=HUB,created_by="fixture",created_at=ts(TODAY),expires_at=ts(TODAY))
    insert(c,"ms_connector_tokens",hub=HUB,token_hash="SYNTHETIC",created_at=ts(TODAY))
    insert(c,"ms_live_cache",hub=HUB,rows_json="[]")
    insert(c,"ms_sync_claims",hub=HUB,source_hash="fixture",claim_token="SYNTHETIC",lease_until=ts(TODAY),claimed_at=ts(TODAY))
    insert(c,"ms_proof_meta_lease_v15",hub=HUB,business_day=TODAY,lease_token="SYNTHETIC",lease_until=1)
    insert(c,"ms_route_latest_meta",id=1,ready=1)
    c.commit();verify_pointer(c)
    return c

def empty(path=":memory:"):
    c=connect(path);schema(c);return c
