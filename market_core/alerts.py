"""Versioned webhook event encoding with optional HMAC signatures."""
from __future__ import annotations
import hashlib, hmac, json
from dataclasses import dataclass
from urllib.request import Request, urlopen
from .models import MarketEvent

@dataclass(frozen=True,slots=True)
class WebhookResponse:
    status:int
    body:str

def encode_event(event:MarketEvent,secret:str|None=None):
    body=json.dumps({"schema_version":1,**event.to_dict()},sort_keys=True,separators=(",",":")).encode()
    headers={"Content-Type":"application/json","X-CATCH-Event-ID":event.event_id}
    if secret:headers["X-CATCH-Signature"]=hmac.new(secret.encode(),body,hashlib.sha256).hexdigest()
    return body,headers

def deliver_webhook(event:MarketEvent,url:str,secret:str|None=None,timeout:float=5.0)->WebhookResponse:
    body,headers=encode_event(event,secret)
    request=Request(url,data=body,headers=headers,method="POST")
    with urlopen(request,timeout=timeout) as response:
        return WebhookResponse(response.status,response.read().decode("utf-8",errors="replace"))
