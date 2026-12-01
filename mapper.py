"""Mapper stage: emit (key, value) pairs from cleaned transport records."""
def map_passengers(records):
    for row in records:
        yield ("route:" + row["route_id"], int(row["passenger_count"]))
        yield ("stop:" + row["stop_name"], int(row["passenger_count"]))
        yield ("hour:" + str(int(row["travel_hour"])), int(row["passenger_count"]))

def map_trips(records):
    for row in records:
        yield ("trips:" + row["route_id"], int(row["trip_count"]))
