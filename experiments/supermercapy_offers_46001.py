"""Prueba focalizada de ofertas inmediatas y campañas de Lidl para CP 46001."""
from __future__ import annotations
import json
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path
from dataclasses import fields, is_dataclass
from supermercapy import RetryPolicy
from supermercapy.consum import Consum, ProductFilters
from supermercapy.lidl import Lidl, ProductFamily

CP = "46001"
RETRY = RetryPolicy(max_attempts=1)
QUERIES = ("leche entera", "huevos", "aceite de oliva", "arroz", "pasta", "café molido")
OUT = Path("supermercapy-46001-offers.json")

def plain(v):
    if is_dataclass(v): return {f.name: plain(getattr(v, f.name)) for f in fields(v)}
    if isinstance(v, dict): return {str(k): plain(x) for k,x in v.items()}
    if isinstance(v, (list, tuple)): return [plain(x) for x in v]
    if isinstance(v, (Decimal, datetime, date)): return str(v)
    if isinstance(v, Enum): return v.value
    if v is None or isinstance(v,(str,int,float,bool)): return v
    return str(v)

def product(p):
    return {
      "id":p.id,"name":p.name,"brand":p.brand,"pack_size_text":p.pack_size_text,
      "price":plain(p.price),"promotions":plain(p.promotions),
      "availability":plain(p.availability),
      "future_prices":plain(getattr(p,"future_prices",None)),
      "url":p.url
    }

def main():
    report={"postal_code":CP,"generated_at":datetime.now().astimezone().isoformat()}
    c=Consum.from_postal_code(CP,timeout=20,retry_policy=RETRY,min_request_interval=.25)
    try:
      report["consum_zone"]=c.zone
      report["consum_offers"]={}
      for q in QUERIES:
        page=c.search_products(q,page_size=30,filters=ProductFilters(offer_immediate=True,offer_deferred=True))
        report["consum_offers"][q]=[product(p) for p in page.products]
      all_offers=c.get_offers(include_deferred=True)
      report["consum_offer_total_including_deferred"]=len(all_offers)
      report["consum_relevant_offer_matches"]={}
      for q in QUERIES:
        terms=[w for w in q.lower().split() if len(w)>2]
        matches=[p for p in all_offers if any(t in p.name.lower() for t in terms)]
        report["consum_relevant_offer_matches"][q]=[product(p) for p in matches[:20]]
    finally: c.close()
    l=Lidl.from_postal_code(CP,family=ProductFamily.GROCERY,timeout=20,retry_policy=RETRY,min_request_interval=.25)
    try:
      report["lidl_binding"]={"store_id":l.store_id,"region":l.region,"zone":l.zone}
      report["lidl_campaigns"]={}
      for week in ("current","next","weekend","weekend_next","permanent_cuts","other_brands"):
        try:
          items=l.get_offers(week=week)
          report["lidl_campaigns"][week]=[product(p) for p in items]
        except Exception as e:
          report["lidl_campaigns"][week]={"error":type(e).__name__+": "+str(e)[:500]}
      try:
        leaves=l.get_leaflets()
        report["lidl_leaflets"]=[{
          "id":x.id,"name":x.name,"offer_starts_on":plain(x.offer_starts_on),
          "offer_ends_on":plain(x.offer_ends_on),"regions":plain(x.regions),
          "store_codes":plain(x.store_codes),"products_count":len(x.products),
          "pdf_url":x.pdf_url
        } for x in leaves]
      except Exception as e: report["lidl_leaflets_error"]=type(e).__name__+": "+str(e)[:500]
    finally: l.close()
    OUT.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("Consum zona:",report.get("consum_zone"))
    print("Consum ofertas totales:",report.get("consum_offer_total_including_deferred"))
    for q,items in report.get("consum_offers",{}).items():
      print("Consum",q,"ofertas filtradas:",len(items))
    for w,items in report.get("lidl_campaigns",{}).items():
      print("Lidl",w, "error" if isinstance(items,dict) else "productos",len(items) if isinstance(items,list) else items)
    print("Lidl folletos:",len(report.get("lidl_leaflets",[])))
    print("Informe:",OUT)

if __name__=="__main__": main()
