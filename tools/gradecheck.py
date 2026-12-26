#!/usr/bin/env python3
"""Source grading check for Brief editions (Admiralty Code).

Usage:
  python3 tools/gradecheck.py data/briefs/*.json          report problems
  python3 tools/gradecheck.py --fix data/briefs/*.json    apply the rules and record gradeWas

Rules (also shown on the Methods page):
  1. A grade is one letter A to F and one number 1 to 6.
  2. The letter rates the outlet, so one outlet carries one letter everywhere.
     Letters come from data/outlets.json. When Brief read a story on a host
     site ("AP via US News"), the letter belongs to the outlet that reported it.
  3. No news outlet gets an A. A is kept for primary records, such as votes,
     court orders, filings and official data, and covers only what the record shows.
  4. The number rates the claim. A 1 needs at least two independent outlets
     named. A single outlet tops out at 2.
  Official statements (a government's own record of what it said or did) can carry a 1 for that record.
  5. If Brief did not open the article, or saw only a headline, the number is
     at least 3. Claims from state media stay at 3 or worse until confirmed elsewhere.
"""
import json, re, sys, os

HERE = os.path.dirname(os.path.abspath(__file__))
REG = json.load(open(os.path.join(HERE, "..", "data", "outlets.json")))
OUTLETS = [(re.compile(o["match"], re.I), o) for o in REG["outlets"]]
HOSTS = re.compile(REG["hostPattern"], re.I)
NOT_READ = re.compile(r"not opened|could not be opened|headline only|headlines only|paraphrased from url|article pages blocked|body was not opened|not seen the|has not seen", re.I)

def split_top(src):
    """Split on semicolons and on commas that start a new outlet, outside parentheses."""
    parts, buf, depth = [], "", 0
    for i, ch in enumerate(src or ""):
        depth += ch == "("
        depth -= ch == ")"
        nxt = (src[i+1:i+3] if i + 2 < len(src) else "")
        if depth == 0 and (ch == ";" or (ch == "," and re.match(r" [A-Z0-9]", nxt or "") and not re.match(r", (citing|with|relaying|quoting|plus)", src[i:i+12]))):
            parts.append(buf); buf = ""
        else:
            buf += ch
    parts.append(buf)
    return parts

def segments(src):
    """Outlets named in a source string, originators first."""
    out = []
    for part in split_top(src):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"(.+?)\s+via\s+(.+)", part, re.I)
        if m:
            out.append(m.group(1).strip())
            continue
        out.append(part)
    return out

def lookup(name):
    n = (name or "").strip()
    for rx, o in OUTLETS:
        if rx.search(n):
            return o
    return None

ORDER = "ABCDEF"
def worse(a, b):
    return a if ORDER.index(a["letter"]) >= ORDER.index(b["letter"]) else b

def cited(seg):
    """Outlets a segment says it is citing or relaying."""
    out = []
    for a in re.findall(r"(?:citing|relaying|quoting|from) ([^,;()]+)", seg, re.I):
        o = lookup(a.strip())
        if o and o.get("letter") not in ("host",):
            out.append(o)
    return out

def originator(src):
    """The outlet whose letter the grade should carry."""
    segs = segments(src)
    for s in segs:
        o = lookup(s)
        if o and o.get("letter") == "host":
            # an aggregator or host: look inside its parentheses or citing clause
            inner = re.findall(r"\((?:citing |with |relaying |republishing |from )?([^)]+)\)|citing ([^,;]+)", s, re.I)
            for a, b in inner:
                o2 = lookup(a or b)
                if o2 and o2.get("letter") != "host":
                    return a or b, o2
            continue
        if o and o.get("republisher"):
            inner = re.search(r"\((?:republishing |reprint of |citing |from )?([^,()]+)", s)
            if inner:
                o2 = lookup(inner.group(1).strip())
                if o2 and o2.get("letter") != "host":
                    return s, o2
        if o:
            for c in cited(s):
                if c.get("type") not in ("Primary document", "Peer reviewed study"):
                    o = worse(o, c)
            return s, o
    return (segs[0] if segs else ""), None

def independent_count(src):
    names = set()
    for s in segments(src):
        o = lookup(s)
        if o and o.get("letter") != "host":
            names.add(o["name"])
        for a in re.findall(r"citing ([^,;)]+)", s, re.I):
            o2 = lookup(a)
            if o2 and o2.get("letter") != "host":
                names.add(o2["name"])
    return len(names)

def suggest(item, text_fields=("summary", "headline", "assessment", "note", "title", "coverage")):
    g = str(item.get("grade") or "")
    src = item.get("source") or item.get("outlet") or ""
    title = item.get("title") or ""
    if not src and title:
        m = re.search(r"\(([^,()]+)", title)
        src = m.group(1) if m else ""
    m = re.fullmatch(r"([A-F])([1-6])", g)
    notes = []
    if not m:
        m2 = re.match(r"([A-F])([1-6])", g)
        if not m2:
            return g, ["unreadable grade"]
        letter, num = m2.group(1), int(m2.group(2))
        notes.append("grade had two values, kept the first")
    else:
        letter, num = m.group(1), int(m.group(2))
    name, o = originator(src)
    if o:
        want = o["letter"]
        if want != letter and want in "ABCDEF" and not (want == "A" and letter != "A"):
            notes.append(f"{o['name']} is {want} in the outlet list")
            letter = want
    elif letter == "A":
        notes.append("unlisted outlet graded A")
    if letter == "A" and (not o or o.get("type") not in ("Primary document", "Peer reviewed study")):
        letter = "B"; notes.append("A is only for primary records")
    if num == 1 and independent_count(src) < 2 and not (o and o.get("type") in ("Primary document", "Peer reviewed study", "Official statement")) and not re.search(r"results", src, re.I):
        num = 2; notes.append("a 1 needs two independent outlets")
    blob = " ".join(str(item.get(k) or "") for k in text_fields) + " " + src + " " + title
    if NOT_READ.search(blob) and num < 3:
        num = 3; notes.append("article not opened, so at most 3")
    if o and o.get("type") == "State media" and num < 3 and independent_count(src) < 2:
        num = 3; notes.append("state media claim not confirmed elsewhere")
    return f"{letter}{num}", notes

def walk(o, path=""):
    if isinstance(o, dict):
        if "grade" in o:
            yield path, o
        for k, v in o.items():
            yield from walk(v, f"{path}.{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from walk(v, f"{path}[{i}]")

def unknown_outlets(files):
    seen = {}
    for p in files:
        for path, it in walk(json.load(open(p))):
            src = it.get("source") or it.get("outlet") or ""
            if src and originator(src)[1] is None:
                seen[originator(src)[0]] = seen.get(originator(src)[0], 0) + 1
    return seen

def main(argv):
    fix = "--fix" in argv
    files = [a for a in argv if not a.startswith("--")]
    total = changed = 0
    for p in files:
        b = json.load(open(p))
        dirty = False
        for path, it in walk(b):
            total += 1
            new, notes = suggest(it)
            if new != it.get("grade"):
                changed += 1
                print(f"{os.path.basename(p)} {path}: {it.get('grade')} -> {new} ({'; '.join(notes)}) | {(it.get('source') or it.get('title') or '')[:70]}")
                if fix:
                    it.setdefault("gradeWas", it.get("grade"))
                    it["grade"] = new
                    it["gradeNote"] = "; ".join(notes)
                    dirty = True
        if fix and dirty:
            json.dump(b, open(p, "w"), ensure_ascii=False)
    unk = unknown_outlets(files)
    print(f"\n{total} graded items, {changed} {'changed' if fix else 'would change'}")
    if unk:
        print(f"{len(unk)} outlet names not in data/outlets.json:")
        for k, v in sorted(unk.items(), key=lambda x: -x[1])[:80]:
            print(f"  {v:>3} {k[:90]}")

if __name__ == "__main__":
    main(sys.argv[1:])
