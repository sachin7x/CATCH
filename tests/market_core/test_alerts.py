from datetime import datetime,timezone
import hashlib,hmac,json
from market_core.alerts import encode_event
from market_core.models import MarketEvent

def test_webhook_payload_is_versioned_and_signed():
    event=MarketEvent("id-1","bullish_breakout",datetime(2026,1,1,tzinfo=timezone.utc),"BTCUSDT","TEST","15m",100,"bullish")
    body,headers=encode_event(event,"secret")
    assert json.loads(body)["schema_version"]==1
    expected=hmac.new(b"secret",body,hashlib.sha256).hexdigest()
    assert headers["X-CATCH-Signature"]==expected
    assert headers["X-CATCH-Event-ID"]=="id-1"
