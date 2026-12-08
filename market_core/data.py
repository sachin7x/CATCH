import csv, json
from datetime import datetime, timezone
from pathlib import Path
from .models import Candle

def load_csv(path, *, symbol="UNKNOWN", venue="UNKNOWN", timeframe="UNKNOWN"):
    with Path(path).open(newline="",encoding="utf-8-sig") as f:
        reader=csv.DictReader(f);required={"timestamp","open","high","low","close","volume"}
        missing=required-set(reader.fieldnames or [])
        if missing:raise ValueError(f"missing CSV columns: {sorted(missing)}")
        previous=None
        for line,row in enumerate(reader,2):
            ts=datetime.fromisoformat(row["timestamp"].replace("Z","+00:00"))
            if ts.tzinfo is None:ts=ts.replace(tzinfo=timezone.utc)
            if previous is not None and ts<=previous:raise ValueError(f"timestamps not increasing at CSV line {line}")
            previous=ts
            buy=float(row["buy_volume"]) if row.get("buy_volume") else None
            sell=float(row["sell_volume"]) if row.get("sell_volume") else None
            yield Candle(ts,float(row["open"]),float(row["high"]),float(row["low"]),float(row["close"]),float(row["volume"]),row.get("symbol") or symbol,row.get("venue") or venue,row.get("timeframe") or timeframe,buy,sell)

def write_events_jsonl(results,path):
    with Path(path).open("w",encoding="utf-8") as f:
        for result in results:
            for event in result.events:f.write(json.dumps(event.to_dict(),sort_keys=True)+"\n")
