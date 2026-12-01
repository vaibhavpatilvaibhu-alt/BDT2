import csv, time
from mapreduce_engine import run_mapreduce

REQUIRED = {"route_id","route_name","stop_name","travel_date","travel_hour","passenger_count"}
def process_csv(path):
    start = time.perf_counter()
    cleaned = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("CSV has no header row.")
        missing = REQUIRED - set(reader.fieldnames)
        if missing:
            raise ValueError("Missing required columns: " + ", ".join(sorted(missing)))
        seen = set()
        for line_no, row in enumerate(reader, start=2):
            try:
                route_id = row["route_id"].strip()
                route_name = row["route_name"].strip()
                stop_name = row["stop_name"].strip()
                date = row["travel_date"].strip()
                hour = int(row["travel_hour"])
                passengers = int(row["passenger_count"])
                trips = int(row.get("trip_count") or 1)
                if not all([route_id, route_name, stop_name, date]): continue
                if not 0 <= hour <= 23 or passengers < 0 or trips < 0: continue
                key = (route_id, stop_name, date, hour, passengers, trips)
                if key in seen: continue
                seen.add(key)
                lat = float(row["latitude"]) if row.get("latitude","").strip() else None
                lon = float(row["longitude"]) if row.get("longitude","").strip() else None
                if lat is not None and not -90 <= lat <= 90: lat = None
                if lon is not None and not -180 <= lon <= 180: lon = None
                cleaned.append({"route_id":route_id,"route_name":route_name,"stop_name":stop_name,
                    "latitude":lat,"longitude":lon,"travel_date":date,"travel_hour":hour,
                    "passenger_count":passengers,"trip_count":trips})
            except (ValueError, TypeError):
                continue
    if not cleaned:
        raise ValueError("No valid records found. Check the CSV values and required columns.")
    result = run_mapreduce(cleaned)
    duration = int((time.perf_counter()-start)*1000)
    return cleaned[:10], cleaned, {"mapper_pairs":result["mapper_pairs"],
                                    "reducer_groups":result["reducer_groups"],"duration_ms":duration}
