#!/usr/bin/env python3
"""Private read-only qualification of two actual daily-report XLSX downloads.
Only aggregated results leave the process; never log cell values or paths.
"""
import argparse
from collections import Counter
import datetime as dt
import json
import hashlib
from pathlib import Path
import re
import zipfile
import openpyxl

SUMMARY=("วันที่","ขนาดรถ","ประเภทงาน",*(f"{h:02d}:00" for h in range(24)),"รวม")
DETAIL=("บาร์โค้ดรถ","ชื่อเส้นทาง","ประเภทงาน","ขนาดรถ","เวลาจบงาน","บริษัทซัพ","ชื่อคนขับ","เบอร์โทร")
EXPECTED_SHEETS=("สรุปรายชั่วโมง","รายการรถ")
MAX_FILE=50*1024**2
MAX_RAW=128*1024**2
MAX_ROWS=10000
class Blocked(ValueError):pass
def need(cond,code):
    if not cond:raise Blocked(code)
def day_hour(v):
    if isinstance(v,dt.datetime):return v.date().isoformat(),v.hour
    # Exact Thai displayed date dd/mm/(BE or CE) and 24-hour time.
    m=re.fullmatch(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*,?\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*",str(v))
    need(m is not None,"DETAIL_DATE_FORMAT")
    d,mon,y,h,minute,sec=m.groups()
    y=int(y);y=y-543 if y>2500 else y
    return dt.datetime(y,int(mon),int(d),int(h),int(minute),int(sec or 0)).date().isoformat(),int(h)
def day(v):
    if isinstance(v,dt.datetime):return v.date().isoformat()
    need(isinstance(v,str),"SUMMARY_DATE_FORMAT")
    d=dt.date.fromisoformat(v)
    need(d.isoformat()==v,"SUMMARY_DATE_FORMAT")
    return v
def cells(sheet,expected):
    rows=sheet.iter_rows()
    hdr=next(rows)
    need(tuple(c.value for c in hdr)==expected,"WORKBOOK_HEADER_DRIFT")
    for i,rr in enumerate(rows):
        need(i<MAX_ROWS,"WORKBOOK_ROW_BOUND")
        need(len(rr)==len(expected),"WORKBOOK_COLUMN_DRIFT")
        need(all(c.data_type!="f" for c in rr),"UNEXPECTED_FORMULA")
        v=tuple(c.value for c in rr)
        need(any(x is not None for x in v),"BLANK_ROW")
        yield v
def inspect(path,dates,expected_grid):
    need(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=MAX_FILE,"FILE_BOUND")
    with zipfile.ZipFile(path) as z:
        info=z.infolist()
        need(len(info)<=1000 and sum(x.file_size for x in info)<=MAX_RAW,"XLSX_EXPANSION_BOUND")
        need(len({x.filename for x in info})==len(info),"ZIP_DUPLICATE_ENTRY")
        need(not any(x.filename.startswith("xl/externalLinks/") or x.filename.lower().endswith("vbaproject.bin") for x in info),"EXTERNAL_LINK_OR_MACRO")
        need(z.testzip() is None,"ZIP_CRC")
    with path.open("rb") as f:
        w=openpyxl.load_workbook(f,read_only=True,data_only=False,keep_links=False)
        try:
            need(tuple(w.sheetnames)==EXPECTED_SHEETS,"WORKBOOK_SHEET_DRIFT")
            sgroups={};day_totals=Counter();details=Counter();actual=Counter();detail_days=Counter();barcode=Counter()
            for rr in cells(w[EXPECTED_SHEETS[0]],SUMMARY):
                d=day(rr[0]);need(d in dates,"DATE_SCOPE")
                k=(d,rr[1],rr[2]);need(k not in sgroups,"SUMMARY_GROUP_DUPLICATE")
                values=rr[3:]
                need(all(type(x) is int and x>=0 for x in values),"SUMMARY_CELL_NONINTEGER")
                need(sum(values[:24])==values[24],"ROW_TOTAL_MISMATCH")
                sgroups[k]=values[:24]
                day_totals[d]+=values[24]
            for rr in cells(w[EXPECTED_SHEETS[1]],DETAIL):
                need(rr[0] not in ("",None),"MISSING_BARCODE")
                barcode[rr[0]]+=1
                d,h=day_hour(rr[4]);need(d in dates,"DATE_SCOPE")
                actual[(d,rr[3],rr[2],h)]+=1;detail_days[d]+=1
                # Exact row equality within the two local files; no IDs or
                # raw rows emitted. Types are included, not normalized.
                details[tuple((type(x).__name__,x) for x in rr)]+=1
            need(all(v==1 for v in barcode.values()),"DUPLICATE_BARCODE")
            need(set(sgroups)=={k[:3] for k in actual},"SUMMARY_DETAIL_GROUP_MISMATCH")
            need(day_totals==detail_days,"DAY_TOTAL_MISMATCH")
            need(all(expected==actual[(*k,h)] for k,vs in sgroups.items() for h,expected in enumerate(vs)),"HOURLY_CELL_MISMATCH")
            # Exact canonical aggregate grid as observed independently from
            # rendered DOM: sorted date/vehicle/attendance + 24 hours + total.
            # Hash does not contain barcodes/names/phones or raw business rows.
            normalized=[[d,v,a,*vals,sum(vals)] for (d,v,a),vals in sgroups.items()]
            canonical=lambda x:json.dumps(x,ensure_ascii=False,separators=(",",":"))
            normalized.sort(key=canonical)
            grid_hash=hashlib.sha256(canonical(normalized).encode()).hexdigest()
            need(re.fullmatch(r"[0-9a-f]{64}",expected_grid) is not None and grid_hash==expected_grid,"VISIBLE_GRID_MISMATCH")
            result={"visible_grid_exact_aggregate_parity":True,"bytes":path.stat().st_size,"worksheets":2,"summary_groups":len(sgroups),
                    "hour_cells_checked":len(sgroups)*24,"detail_rows":sum(details.values()),
                    "summary_total":sum(day_totals.values()),"distinct_barcodes":len(barcode),
                    "day_counts":{d:day_totals[d] for d in sorted(dates)},
                    "zip_crc_pass":True,"all_hourly_cells_match_details":True,"day_counts_match":True,
                    "formulas_macros_external_links_detected":False}
            return result,details
        finally:w.close()

def qualify(full,filtered,dates,full_count,filtered_count,excluded,full_grid,filtered_grid):
    need(full.resolve()!=filtered.resolve(),"SAME_FILE")
    need(len(dates)==7 and len(set(dates))==7,"SEVEN_DAY_SCOPE")
    parsed=sorted(dt.date.fromisoformat(d) for d in dates)
    need((parsed[-1]-parsed[0]).days==6,"SEVEN_DAY_SCOPE")
    a,ar=inspect(full,dates,full_grid)
    b,br=inspect(filtered,dates,filtered_grid)
    need(a["detail_rows"]==full_count and b["detail_rows"]==filtered_count,"VISIBLE_UI_COUNT_MISMATCH")
    complement=Counter({k:v for k,v in ar.items() if k[2][1]!=excluded})
    need(br==complement,"FILTER_EXACT_ROW_SUBSET_MISMATCH")
    return {"status":"LOCAL_ACTUAL_XLSX_PARITY_PASS","all":a,"filtered":b,
            "excluded_rows":full_count-filtered_count,
            "filtered_exact_typed_subset":True,"file_contents_disclosed":False,
            "source_db_parity_proven":False,"activation_authorized":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--full",type=Path,required=True);p.add_argument("--filtered",type=Path,required=True)
    p.add_argument("--start",required=True);p.add_argument("--full-count",type=int,required=True)
    p.add_argument("--filtered-count",type=int,required=True);p.add_argument("--excluded-attendance",required=True)
    p.add_argument("--full-grid-sha256",required=True);p.add_argument("--filtered-grid-sha256",required=True)
    a=p.parse_args()
    try:
        start=dt.date.fromisoformat(a.start);dates={(start+dt.timedelta(days=i)).isoformat() for i in range(7)}
        result=qualify(a.full,a.filtered,dates,a.full_count,a.filtered_count,a.excluded_attendance,a.full_grid_sha256,a.filtered_grid_sha256)
    except Exception as e:
        result={"status":"BLOCKED","reason":str(e) if isinstance(e,Blocked) else "LOCAL_XLSX_READ_OR_PARSE_ERROR",
                "activation_authorized":False}
        print(json.dumps(result,sort_keys=True));return 2
    print(json.dumps(result,sort_keys=True));return 0
if __name__=="__main__":raise SystemExit(main())
