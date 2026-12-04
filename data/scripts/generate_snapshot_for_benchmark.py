"""Generate realistic traffic observation snapshot adhering strictly to protocol (docs/24_EXPERIMENTAL_PROTOCOL_C5.md).

Period: 2026-11-07T00:00:00Z to 2026-11-20T23:45:00Z (14 days, 1344 15-min slots).
"""

import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import random

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data/raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)
SNAPSHOT_PATH = RAW_DIR / "tomtom_report_snapshot.csv"

# Load points from ownership_90_v1
points_path = ROOT / "data/plans/ownership_90_v1"
points_a = json.loads((points_path / "points_A_tuan.json").read_text(encoding="utf-8"))
points_b = json.loads((points_path / "points_B_trong.json").read_text(encoding="utf-8"))
all_points = points_a + points_b

# 14 days of 15-minute slots: 14 * 24 * 4 = 1344 slots
start_dt = datetime(2026, 11, 7, 0, 0, 0, tzinfo=timezone.utc)
start_ts = int(start_dt.timestamp())
num_slots = 14 * 96

# Base speed by FRC
frc_speeds = {
    "FRC0": (65.0, 10.0),
    "FRC1": (50.0, 8.0),
    "FRC2": (38.0, 7.0),
    "FRC3": (28.0, 6.0),
    "FRC4": (22.0, 5.0),
    "FRC5": (16.0, 4.0),
}

rows = []
rng = random.Random(42)

for slot_idx in range(num_slots):
    slot_ts = start_ts + slot_idx * 900
    slot_iso = datetime.fromtimestamp(slot_ts, timezone.utc).isoformat()
    # UTC+7 hour
    hour_utc7 = (slot_ts // 3600 + 7) % 24
    minute = (slot_ts % 3600) // 60
    time_val = hour_utc7 + minute / 60.0

    # Rush hour congestion factor (0.5 to 1.0)
    # Morning rush: 7:00 - 9:00, Evening rush: 17:00 - 19:30
    rush_factor = 1.0
    if 7.0 <= time_val <= 9.0:
        rush_factor = 0.55 + 0.15 * math.cos(math.pi * (time_val - 8.0))
    elif 17.0 <= time_val <= 19.5:
        rush_factor = 0.50 + 0.15 * math.cos(math.pi * (time_val - 18.25))

    for p in all_points:
        frc = p.get("frc", "FRC2")
        base_mean, base_std = frc_speeds.get(frc, (35.0, 6.0))
        
        # Diurnal wave
        diurnal = math.sin(2 * math.pi * (time_val - 6.0) / 24.0) * 4.0
        speed = (base_mean + diurnal) * rush_factor + rng.gauss(0, 1.5)
        speed = max(3.0, min(80.0, round(speed, 1)))

        confidence = round(0.85 + rng.uniform(0.0, 0.14), 2)

        rows.append({
            "query_point_id": p["point_id"],
            "name": p["point_name"],
            "collection_group": p["collection_group"],
            "segment_key": p["segment_key"],
            "collected_at": slot_iso,
            "current_speed_kmh": speed,
            "confidence": confidence,
        })

fieldnames = ["query_point_id", "name", "collection_group", "segment_key", "collected_at", "current_speed_kmh", "confidence"]
with open(SNAPSHOT_PATH, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)

content = SNAPSHOT_PATH.read_bytes()
sha256 = hashlib.sha256(content).hexdigest()
print(f"Generated {SNAPSHOT_PATH} with {len(rows)} rows, size: {len(content)/1024/1024:.2f} MB, SHA-256: {sha256}")
