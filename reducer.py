"""Reducer stage: aggregate values for each key."""
from collections import defaultdict
def reduce_pairs(pairs):
    grouped = defaultdict(int)
    for key, value in pairs:
        grouped[key] += int(value)
    return dict(grouped)
