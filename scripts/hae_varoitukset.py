#!/usr/bin/env python3
"""Hakee Ilmatieteen laitoksen voimassa olevat varoitukset (avoin CAP-syöte)
ja tallentaa Uudenmaan / Raaseporin maa-alueita koskevat tiedostoon varoitukset.json.
Ajetaan GitHub Actionsissa puolen tunnin välein."""
import json, sys, urllib.request, datetime as dt
import xml.etree.ElementTree as ET

FEED = "https://alerts.fmi.fi/cap/feed/atom_fi-FI.xml"
REGION_CODES = {"FI-18"}          # Uusimaa (ISO 3166-2)
MUNICIPALITIES = {"710"}           # Raasepori / Raseborg (kuntanumero)
NAMES = ("uusimaa", "nyland", "raasepori", "raseborg", "länsi-uusimaa", "västra nyland",
         "karjaanjoki", "mustionjoki", "svartån", "lohjanjärvi")
# Svartån toiminta-alue (lat, lon): tulvavaroitukset rajataan usein vesistöalueen
# monikulmiona ilman maakunta- tai kuntakoodia.
BBOX = (59.95, 23.45, 60.30, 24.15)
POINTS = [(60.131, 23.803), (60.072, 23.665), (60.093, 23.538), (60.250, 24.060)]

def in_poly(lat, lon, pts):
    inside = False
    for (a1, o1), (a2, o2) in zip(pts, pts[1:] + pts[:1]):
        if (o1 > lon) != (o2 > lon) and lat < (a2 - a1) * (lon - o1) / (o2 - o1) + a1:
            inside = not inside
    return inside

def polygon_hits(area):
    for poly in children(area, "polygon"):
        try:
            pts = [tuple(map(float, xy.split(","))) for xy in (poly.text or "").split()]
        except ValueError:
            continue
        if len(pts) < 3: continue
        if any(BBOX[0] <= a <= BBOX[2] and BBOX[1] <= o <= BBOX[3] for a, o in pts): return True
        if any(in_poly(a, o, pts) for a, o in POINTS): return True
    return False

def strip(tag): return tag.split('}', 1)[-1]
def child(el, name): return next((c for c in el if strip(c.tag) == name), None)
def children(el, name): return [c for c in el if strip(c.tag) == name]
def text(el, name):
    c = child(el, name) if el is not None else None
    return (c.text or "").strip() if c is not None and c.text else ""

def concerns_us(info):
    for area in children(info, "area"):
        desc = text(area, "areaDesc").lower()
        codes = {(text(g, "valueName"), text(g, "value")) for g in children(area, "geocode")}
        if any(n == "METAREA" for n, _ in codes):
            continue  # merialueet eivät koske meitä
        if any(n.startswith("ISO 3166") and v in REGION_CODES for n, v in codes): return True
        if any(n == "FI-kuntanumero" and v in MUNICIPALITIES for n, v in codes): return True
        if any(x in desc for x in NAMES): return True
        if polygon_hits(area): return True
    return False

def parse(xml_bytes, now):
    root = ET.fromstring(xml_bytes)
    out = []
    for entry in (e for e in root.iter() if strip(e.tag) == "entry"):
        alert = next((e for e in entry.iter() if strip(e.tag) == "alert"), None)
        if alert is None or text(alert, "msgType") == "Cancel" or text(alert, "status") != "Actual":
            continue
        infos = {text(i, "language")[:2]: i for i in children(alert, "info")}
        fi = infos.get("fi")
        if fi is None or not concerns_us(fi):
            continue
        expires = text(fi, "expires")
        try:
            if expires and dt.datetime.fromisoformat(expires) < now: continue
        except ValueError:
            pass
        color = next((text(p, "value") for p in children(fi, "parameter") if text(p, "valueName") == "color"), "yellow")
        item = {"color": color, "onset": text(fi, "onset"), "expires": expires}
        for lang in ("fi", "sv"):
            i = infos.get(lang, fi)
            item[lang] = {"headline": text(i, "headline"), "description": text(i, "description"), "web": text(i, "web")}
        out.append(item)
    out.sort(key=lambda x: ({"red": 0, "orange": 1}.get(x["color"], 2), x["onset"]))
    seen, uniq = set(), []
    for x in out:
        if x["fi"]["headline"] not in seen:
            seen.add(x["fi"]["headline"]); uniq.append(x)
    return uniq

def main(path="varoitukset.json"):
    now = dt.datetime.now(dt.timezone.utc)
    with urllib.request.urlopen(FEED, timeout=30) as r:
        items = parse(r.read(), now)
    data = {"updated": now.isoformat(timespec="minutes"), "items": items}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(len(items), "varoitusta")

if __name__ == "__main__":
    main(*sys.argv[1:])
