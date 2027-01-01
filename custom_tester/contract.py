"""Public contract, validation and the saved API document library."""
import json
from urllib.parse import urlencode
from zipfile import ZipFile
from scenarios import ROOT

DOCS, PDFS = [], {}
with ZipFile(ROOT / "docker-info.zip") as archive:
    API = archive.read("docker-info/API.md")
    OPENAPI = archive.read("docker-info/openapi.json")
    SCHEMAS = json.loads(OPENAPI)["components"]["schemas"]
    for path in sorted(archive.namelist()):
        if "/bank-docs/" not in path or not path.endswith(".md"):
            continue
        _, meta, body = archive.read(path).decode("utf-8-sig").replace("\r", "").split("---", 2)
        doc = {}
        for line in meta.strip().splitlines():
            k, v = line.split(": ", 1)
            if k != "our_note":
                doc[k] = None if v == "None" else v.strip('"')
        doc.update(body=body.strip(), attachment=None)
        if path[:-3] + ".pdf" in archive.namelist():
            i = doc["id"]
            PDFS[i] = archive.read(path[:-3] + ".pdf")
            doc.update(body=None, attachment=dict(id=i, name=i+".pdf", content_type="application/pdf",
                                                 url=f"/v1/documents/{i}/file"))
        DOCS.append(doc)

class Error(Exception):
    def __init__(self, status, code, message="", **kw):
        super().__init__(message or code)
        self.status = status
        self.body = dict(error=code, message=message or code.replace("_"," ").capitalize(), **kw)


def validate(name, body):
    if not isinstance(body, dict):
        raise Error(400, "INVALID_BODY")
    if name == "NewAction":
        if "type" not in body:
            raise Error(400, "MISSING_FIELD", field="type")
        mapping = SCHEMAS[name]["discriminator"]["mapping"]
        if not isinstance(body["type"], str) or body["type"] not in mapping:
            raise Error(400, "INVALID_VALUE", field="type")
        name = mapping[body["type"]].split("/")[-1]
    schema = SCHEMAS[name]
    for k in schema["required"]:
        if k not in body:
            raise Error(400, "MISSING_FIELD", field=k)
    for k, v in body.items():
        p = schema["properties"].get(k)
        if not p:
            raise Error(400, "UNKNOWN_FIELD", field=k)
        if type(v) is not {"string": str, "integer": int, "array": list}[p["type"]]:
            raise Error(400, "WRONG_TYPE", field=k)
        if isinstance(v, list):
            if not all(isinstance(x, str) for x in v):
                raise Error(400, "WRONG_TYPE", field=k)
            if len(v) < p.get("minItems", 0):
                raise Error(400, "INVALID_VALUE", field=k)
        if (v not in p.get("enum", [v]) or v != p.get("const", v)
                or ("minimum" in p and v < p["minimum"]) or ("maximum" in p and v > p["maximum"])):
            raise Error(400, "INVALID_VALUE", field=k)


def number(q, key, default=0, lo=0, hi=999999999):
    try:
        value = int(q.get(key, default))
        if lo <= value <= hi:
            return value
    except (ValueError, TypeError):
        pass
    raise Error(400, "INVALID_VALUE", field=key)


def documents(path, q, run=None):
    offset, limit = number(q, "offset"), number(q, "limit", 20, 1, 50)
    if q.get("format") not in (None, "PDF", "TEXT"):
        raise Error(400, "INVALID_VALUE", field="format")
    docs = DOCS
    if run:
        docs = [dict(d, withdrawn_at=run.changed if d["id"] == "DW-C11" else None) for d in DOCS]
        if run.changed:
            docs.append(dict(run.policy, withdrawn_at=None))
    docs = [d for d in docs if (not q.get("issuer") or d["issuer"] == q["issuer"])
            and (not q.get("format") or q["format"] == ("PDF" if d["attachment"] else "TEXT"))]
    link = path + "?" + urlencode(dict(q, offset=offset+limit)) if offset+limit < len(docs) else None
    return dict(total=len(docs), limit=limit, offset=offset, next=link, documents=docs[offset:offset+limit])
