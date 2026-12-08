import argparse, json
from .data import load_csv, write_events_jsonl
from .engine import MarketCoreEngine

def main():
    p=argparse.ArgumentParser(description="Replay CATCH Market Core on OHLCV CSV")
    p.add_argument("csv");p.add_argument("--symbol",default="UNKNOWN");p.add_argument("--venue",default="UNKNOWN");p.add_argument("--timeframe",default="UNKNOWN");p.add_argument("--events",default="market_core_events.jsonl")
    a=p.parse_args();results=MarketCoreEngine().replay(load_csv(a.csv,symbol=a.symbol,venue=a.venue,timeframe=a.timeframe))
    write_events_jsonl(results,a.events)
    print(json.dumps({"bars_processed":len(results),"events_emitted":sum(len(x.events) for x in results),"final_metrics":results[-1].metrics if results else {},"events_file":a.events},indent=2,default=str))
if __name__=="__main__":main()
