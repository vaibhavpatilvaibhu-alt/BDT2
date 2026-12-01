from mapreduce_engine import run_mapreduce

def test_mapreduce_aggregates_route_and_hour():
    records = [
        {"route_id": "R1", "passenger_count": 10, "stop_name": "A", "travel_hour": 8, "trip_count": 1},
        {"route_id": "R1", "passenger_count": 15, "stop_name": "B", "travel_hour": 8, "trip_count": 2},
    ]
    result = run_mapreduce(records)["results"]
    assert result["route:R1"] == 25
    assert result["hour:8"] == 25
    assert result["trips:R1"] == 3
