"""Local MapReduce-style engine: map -> shuffle/sort -> reduce."""
from collections import defaultdict
from mapper import map_passengers, map_trips
from reducer import reduce_pairs

def run_mapreduce(records):
    mapped = list(map_passengers(records)) + list(map_trips(records))
    shuffled = defaultdict(list)
    for key, value in mapped:
        shuffled[key].append(value)
    # Deterministic sorted keys simulate shuffle/sort grouping.
    sorted_pairs = [(key, value) for key in sorted(shuffled) for value in shuffled[key]]
    reduced = reduce_pairs(sorted_pairs)
    return {"mapper_pairs": len(mapped), "reducer_groups": len(shuffled),
            "results": reduced, "intermediate": sorted_pairs}
