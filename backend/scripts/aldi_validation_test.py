#!/usr/bin/env python3
"""Validación específica del catálogo regional público de ALDI España."""
import json, os, subprocess
queries = [
    "leche entera",
    "huevos frescos",
    "aceite de oliva virgen extra",
    "arroz redondo",
    "pasta tiburones",
    "yogur natural 0%",
]
env=os.environ.copy()
env["GROCERY_ALDI_REGION"]="pen"
out={}
for q in queries:
    p=subprocess.run(["grocery","--store","aldi","search",q,"--limit","12","--json"],
                     capture_output=True,text=True,timeout=40,env=env)
    try: data=json.loads(p.stdout) if p.stdout.strip() else None
    except json.JSONDecodeError: data=p.stdout[:4000]
    out[q]={"exit_code":p.returncode,"results":data,"stderr":p.stderr.strip()[:1000]}
    print(json.dumps({"query":q,**out[q]},ensure_ascii=False))
with open("aldi-validation-results.json","w",encoding="utf-8") as f:
    json.dump(out,f,ensure_ascii=False,indent=2)
