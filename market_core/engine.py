"""Standalone deterministic MARKET CORE engine. Formulas are independent approximations."""
from __future__ import annotations
from datetime import time
from zoneinfo import ZoneInfo
from typing import Iterable
from .config import MarketCoreConfig
from .models import Candle, EngineResult, MarketEvent, Zone

class MarketCoreEngine:
    def __init__(self, config: MarketCoreConfig | None = None):
        self.config=config or MarketCoreConfig()
        self.candles=[]; self.zones=[]; self.events_count=0; self.cvd=0.0; self.cvd_smoothed=None
        self.cvd_values=[]; self.trade=None; self.armed_range=None; self.sequence_step=0; self.sequence_start=None
        self.prev_low=None; self.prev_high=None; self.last_timestamp=None

    def _event(self,c,i,name,price,direction=None,zone_id=None,quality=None,**payload):
        self.events_count+=1
        eid=f"{c.symbol}:{c.timeframe}:{c.timestamp.isoformat()}:{self.events_count}:{name}"
        return MarketEvent(eid,name,c.timestamp,c.symbol,c.venue,c.timeframe,float(price),direction,zone_id,quality,{"bar_index":i,**payload})

    @staticmethod
    def _sma(xs,n):
        return sum(xs[-n:])/n if len(xs)>=n else None

    def _atr(self):
        n=self.config.atr_length
        if len(self.candles)<n+1:return None
        tr=[]
        for i in range(len(self.candles)-n,len(self.candles)):
            c,p=self.candles[i],self.candles[i-1]
            tr.append(max(c.high-c.low,abs(c.high-p.close),abs(c.low-p.close)))
        return sum(tr)/n

    def _fvg(self):
        if len(self.candles)<3:return None
        a,_,c=self.candles[-3:]
        if c.low>a.high:return "bullish",c.low,a.high
        if c.high<a.low:return "bearish",a.low,c.high
        return None

    def _volume_ratio(self):
        vols=[c.volume for c in self.candles]
        base=self._sma(vols[:-1],self.config.volume_length)
        return sum(vols[-3:])/(base*3) if base and base>0 and len(vols)>=3 else None

    def _add_zone(self,c,i,kind,direction,upper,lower,ratio):
        zid=f"{c.symbol}:{c.timeframe}:{i}:{kind}:{len(self.zones)}"
        z=Zone(zid,kind,direction,float(upper),float(lower),i,c.timestamp,ratio)
        self.zones.append(z)
        cap=self.config.max_liquidity_voids if kind=="liquidity_void" else self.config.max_order_blocks
        same=[x for x in self.zones if x.active and x.kind==kind]
        while len(same)>cap:
            oldest=min(same,key=lambda x:x.created_index);oldest.active=False;same.remove(oldest)
        return z

    def _structure(self,c,i,out):
        for z in self.zones:
            if not z.active or z.kind=="liquidity_void":continue
            inside=c.high>=z.lower and c.low<=z.upper
            touch=i>z.created_index and inside and not z.inside
            z.inside=inside
            if touch:
                z.touched=True;z.retests+=1
                if z.kind=="order_block":
                    out.append(self._event(c,i,f"{z.direction}_ob_touch",c.close,z.direction,z.zone_id,retest=z.retests,age_bars=i-z.created_index))
            if z.kind=="order_block" and self.config.enable_breakers:
                invalid=(z.direction=="bullish" and c.close<z.lower) or (z.direction=="bearish" and c.close>z.upper)
                if invalid:
                    z.direction="bearish" if z.direction=="bullish" else "bullish";z.kind="breaker";z.touched=False;z.inside=False
                    out.append(self._event(c,i,f"{z.direction}_breaker_created",c.close,z.direction,z.zone_id))
            elif z.kind=="breaker":
                invalid=(z.direction=="bullish" and c.close<z.lower) or (z.direction=="bearish" and c.close>z.upper)
                if invalid:
                    z.active=False;out.append(self._event(c,i,"breaker_invalidated",c.close,z.direction,z.zone_id))
        if self.config.remove_overlapping_breakers:
            obs=[z for z in self.zones if z.active and z.kind=="order_block"]
            for b in [z for z in self.zones if z.active and z.kind=="breaker"]:
                if any(b.upper>=o.lower and o.upper>=b.lower for o in obs):
                    b.active=False;out.append(self._event(c,i,"breaker_overlap_removed",c.close,b.direction,b.zone_id))

    def _consolidation(self):
        n=self.config.consolidation_length
        if len(self.candles)<n:return False,0.0,0.0,{}
        w=self.candles[-n:];hi=max(x.high for x in w);lo=min(x.low for x in w);atr=self._atr()
        if atr is None or atr<=0:return False,hi,lo,{}
        closes=[x.close for x in w];path=sum(abs(closes[j]-closes[j-1]) for j in range(1,len(closes)))
        efficiency=abs(closes[-1]-closes[0])/path if path else 0.0
        tol=atr*.15;density=sum(x.high>=hi-tol for x in w)+sum(x.low<=lo+tol for x in w)
        mode=self.config.consolidation_mode
        active=(hi-lo<=atr*self.config.consolidation_atr_max if mode=="volatility_contraction" else efficiency<=self.config.directional_efficiency_max if mode=="directional_efficiency" else density>=self.config.structural_density_min)
        return active,hi,lo,{"range_height":hi-lo,"atr":atr,"efficiency":efficiency,"density":density}

    def _trade_update(self,c,i,out):
        if self.trade is None or i<=self.trade["entry_index"]:return
        t=self.trade
        stop=c.low<=t["stop"] if t["direction"]=="bullish" else c.high>=t["stop"]
        if stop:
            out.append(self._event(c,i,"consolidation_stop_loss_hit",t["stop"],t["direction"]));self.trade=None;return
        for k,target in enumerate(t["targets"]):
            hit=c.high>=target if t["direction"]=="bullish" else c.low<=target
            if hit and not t["done"][k]:
                t["done"][k]=True;out.append(self._event(c,i,f"consolidation_tp{k+1}_hit",target,t["direction"]))
        if all(t["done"]):self.trade=None

    def _void_update(self,c,i,out):
        for z in self.zones:
            if not z.active or z.kind!="liquidity_void" or i<=z.created_index:continue
            prior=z.fill_pct;height=max(z.upper-z.lower,1e-12)
            intersects=c.high>=z.lower and c.low<=z.upper
            if not intersects:
                depth=0.0
            elif z.direction=="bullish":
                depth=max(0.0,min(height,z.upper-max(c.low,z.lower)))
            else:
                depth=max(0.0,min(height,min(c.high,z.upper)-z.lower))
            z.fill_pct=max(prior,min(1.0,depth/height))
            if z.fill_pct>prior and not z.touched:
                z.touched=True;out.append(self._event(c,i,f"{z.direction}_void_retest",c.close,z.direction,z.zone_id,fill_pct=z.fill_pct))
            threshold=self.config.void_fill_alert_pct/100
            if prior<threshold<=z.fill_pct:out.append(self._event(c,i,f"{z.direction}_void_fill_threshold",c.close,z.direction,z.zone_id,fill_pct=z.fill_pct))
            if z.fill_pct>=.999:
                z.active=False;out.append(self._event(c,i,f"{z.direction}_void_filled",c.close,z.direction,z.zone_id))

    def _divergence(self,c,i,out):
        l,r=self.config.pivot_left,self.config.pivot_right;p=i-r
        if p<l or len(self.candles)<l+r+1:return
        w=self.candles[p-l:p+r+1];pivot=self.candles[p];cvd=self.cvd_values[p]
        atr=self._atr();atr_ok=lambda distance:self.config.divergence_atr_filter==0 or (atr is not None and distance>=atr*self.config.divergence_atr_filter)
        if pivot.low==min(x.low for x in w):
            cur=(p,pivot.low,cvd);prev=self.prev_low
            if prev and p-prev[0]>=self.config.min_pivot_spacing and cur[1]<prev[1] and cur[2]>prev[2] and atr_ok(abs(cur[1]-prev[1])):
                out.append(self._event(c,i,"bullish_cvd_divergence",c.close,"bullish",quality=self.cvd_quality,pivot_index=p,confirmation_index=i))
            self.prev_low=cur
        if pivot.high==max(x.high for x in w):
            cur=(p,pivot.high,cvd);prev=self.prev_high
            if prev and p-prev[0]>=self.config.min_pivot_spacing and cur[1]>prev[1] and cur[2]<prev[2] and atr_ok(abs(cur[1]-prev[1])):
                out.append(self._event(c,i,"bearish_cvd_divergence",c.close,"bearish",quality=self.cvd_quality,pivot_index=p,confirmation_index=i))
            self.prev_high=cur

    def _session_ok(self,c):
        if not self.config.sequence_session:return True
        start_s,end_s=self.config.sequence_session.split("-",1)
        local=c.timestamp.astimezone(ZoneInfo(self.config.sequence_timezone)).time()
        start,end=time.fromisoformat(start_s),time.fromisoformat(end_s)
        return start<=local<=end if start<=end else local>=start or local<=end

    def _sequence(self,c,i,out,conditions,steps):
        if not steps or not self._session_ok(c):return
        if self.sequence_step and self.sequence_start is not None and i-self.sequence_start>self.config.sequence_max_bars:
            self.sequence_step=0;self.sequence_start=None
        while self.sequence_step<len(steps) and not (steps[self.sequence_step].get("conditions") or steps[self.sequence_step].get("external")):self.sequence_step+=1
        if self.sequence_step>=len(steps):self.sequence_step=0;self.sequence_start=None;return
        step=steps[self.sequence_step]
        matched=all(conditions.get(name,False) for name in step["conditions"])
        matched=matched and all(fn(c) for fn in step.get("external",[]))
        if matched:
            if self.sequence_start is None:self.sequence_start=i
            self.sequence_step+=1
            while self.sequence_step<len(steps) and not (steps[self.sequence_step].get("conditions") or steps[self.sequence_step].get("external")):self.sequence_step+=1
            if self.sequence_step>=len(steps):
                out.append(self._event(c,i,"custom_sequence_complete",c.close));self.sequence_step=0;self.sequence_start=None

    def process(self,candle:Candle,sequence:list[dict]|None=None)->EngineResult:
        if self.last_timestamp is not None and candle.timestamp<=self.last_timestamp:raise ValueError("candles must be strictly chronological")
        delta,quality=candle.delta(self.config.cvd_source);self.cvd+=delta;self.cvd_quality=quality
        alpha=2/(self.config.cvd_smoothing+1)
        self.cvd_smoothed=self.cvd if self.cvd_smoothed is None else self.cvd_smoothed+alpha*(self.cvd-self.cvd_smoothed)
        self.cvd_values.append(self.cvd_smoothed);self.candles.append(candle);self.last_timestamp=candle.timestamp
        i=len(self.candles)-1;out=[];ratio=self._volume_ratio();fvg=self._fvg()
        if fvg and self.config.enable_order_blocks and ratio is not None and ratio>=self.config.order_block_volume_ratio:
            d,hi,lo=fvg;z=self._add_zone(candle,i,"order_block",d,hi,lo,ratio)
            out.append(self._event(candle,i,f"{d}_ob_created",candle.close,d,z.zone_id,volume_ratio=ratio))
        self._structure(candle,i,out)
        active,hi,lo,con_metrics=self._consolidation()
        if active:self.armed_range=(hi,lo)
        breakout=None
        if self.armed_range and i:
            old=self.candles[-2].close
            if candle.close>self.armed_range[0] and old<=self.armed_range[0]:breakout="bullish"
            elif candle.close<self.armed_range[1] and old>=self.armed_range[1]:breakout="bearish"
        if breakout:
            rh,rl=self.armed_range;height=rh-rl;sign=1 if breakout=="bullish" else -1
            targets=tuple(candle.close+sign*height*m for m in self.config.target_multipliers)
            stop=rl if sign==1 else rh
            self.trade={"direction":breakout,"entry_index":i,"stop":stop,"targets":targets,"done":[False]*3}
            out.append(self._event(candle,i,f"{breakout}_breakout",candle.close,breakout,stop=stop,targets=targets,range_high=rh,range_low=rl))
            self.armed_range=None
        self._trade_update(candle,i,out)
        if fvg and self.config.enable_liquidity_voids:
            d,upper,lower=fvg;atr=self._atr()
            if atr and upper-lower>=atr*self.config.void_atr_multiple:
                z=self._add_zone(candle,i,"liquidity_void",d,upper,lower,ratio)
                out.append(self._event(candle,i,f"{d}_void_created",candle.close,d,z.zone_id,aggressive_volume=bool(ratio and ratio>=self.config.aggressive_volume_ratio),volume_ratio=ratio))
        self._void_update(candle,i,out);self._divergence(candle,i,out)
        conditions={e.name:True for e in out}
        self._sequence(candle,i,out,conditions,sequence)
        metrics={"volume_ratio_3bar":ratio,"cvd":self.cvd,"cvd_smoothed":self.cvd_smoothed,"cvd_data_quality":quality,"atr":self._atr(),"consolidation":con_metrics,"active_order_blocks":sum(z.active and z.kind=="order_block" for z in self.zones),"active_breakers":sum(z.active and z.kind=="breaker" for z in self.zones),"active_voids":sum(z.active and z.kind=="liquidity_void" for z in self.zones),"config_hash":self.config.config_hash}
        return EngineResult(i,candle,out,[z for z in self.zones if z.active],metrics)

    def replay(self,candles:Iterable[Candle],sequence:list[dict]|None=None):
        return [self.process(c,sequence) for c in candles]
