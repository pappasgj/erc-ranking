#!/usr/bin/env python3
"""Refresh the ERC rankings from CORDIS. Python 3 standard library only.

  python3 scripts/update.py                  download CORDIS, then rebuild data/ and index.html
  python3 scripts/update.py --cordis DIR     use CORDIS files already in DIR (zips, or folders fp7, h2020, HORIZON)

A grant counts only for its official host in CORDIS; a Synergy grant counts for each host taking part.
Writes data/*.csv, data/rankings.json, data/review.md (what a person must check) and index.html.
"""
import argparse, csv, datetime, io, json, os, re, sys, tempfile, urllib.request, zipfile
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETS = ("fp7", "h2020", "HORIZON")
URL = "https://cordis.europa.eu/data/cordis-%sprojects-csv.zip"
TYPES = ("StG", "CoG", "AdG", "SyG")
TOP = 300
TOP_CENTERS = 100
POOL = 1        # every host with at least one grant since 2007 is in its national ranking, in every country
DECADE = 10     # "past ten years" = the latest call year and the ten before it
OUTSIDE = {"US", "AU", "CA", "NZ", "ZA", "BR", "CL", "GH", "IN", "JP", "KE", "KR", "MG", "NA", "SG", "TZ", "UG"}   # not in the EU or associated with the ERC: partners in Synergy grants, not ranked
csv.field_size_limit(10 ** 8)


def cfg(name):
    with open(os.path.join(ROOT, "config", name), encoding="utf-8") as f:
        return json.load(f)


def table(text):
    """CORDIS quotes every field but does not escape inner quotes, so split on the exact separator."""
    lines = [x.rstrip("\r") for x in text.split("\n") if x.strip()]
    head = lines[0].lstrip("\ufeff")[1:-1].split('";"')
    for x in lines[1:]:
        yield dict(zip(head, x[1:-1].split('";"')))


def read(folder, s, name):
    for d in (s, "x_" + s):
        p = os.path.join(folder, d, name + ".csv")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                return f.read()
    with zipfile.ZipFile(os.path.join(folder, "cordis-%sprojects-csv.zip" % s)) as z:
        member = next(n for n in z.namelist() if n.split("/")[-1] == name + ".csv")
        return z.read(member).decode("utf-8")


def grant_type(r):
    scheme = r["fundingScheme"].upper()
    call = " ".join((r["topics"], r["masterCall"], r["subCall"], scheme)).upper()
    if "SYG" in call:
        return "SyG", call
    for codes, t in ((("ERC-SG", "ERC-STG"), "StG"), (("ERC-CG", "ERC-COG"), "CoG"), (("ERC-AG", "ERC-ADG"), "AdG")):
        if scheme in codes:
            return t, call
    for code, t in (("STG", "StG"), ("COG", "CoG"), ("ADG", "AdG")):
        if code in call:
            return t, call
    return "?", call


def load(folder):
    grants, hosts, left = {}, [], set()
    for s in SETS:
        for r in table(read(folder, s, "project")):
            f = r.get("fundingScheme", "")
            if not r["id"].isdigit() or "ERC" not in f or re.search("POC|LVG", f):
                continue
            t, call = grant_type(r)
            y = re.search(r"ERC-(20\d\d)-", call)
            grants[r["id"]] = dict(acronym=r["acronym"], type=t, year=int(y.group(1)) if y else 0)
        for r in table(read(folder, s, "organization")):
            g = grants.get(r.get("projectID"))
            if g and (r["role"] == "coordinator" or (g["type"] == "SyG" and r["role"] == "participant")):
                hosts.append((r["projectID"], r["organisationID"], r["name"], r["activityType"], r["country"]))
                if r["role"] == "coordinator" and r.get("endOfParticipation", "").lower() == "true":
                    left.add((r["projectID"], r["organisationID"]))
    # A moved grant lists its old and new coordinator: keep only the current one.
    stay = {h[0] for h in hosts if h[:2] not in left}
    return grants, [h for h in hosts if h[:2] not in left or h[0] not in stay]


def tidy(name):
    """CORDIS spells some names with stray commas or capitals: "Yaniv ZIV", "Paul, Jean Dupont"."""
    name = re.sub(r"\s+", " ", name.replace(",", " ")).strip()
    def fix(m):
        w = m.group(0)
        return w.capitalize() if re.search("[AEIOUYÀ-Ý]", w) else w
    name = re.sub(r"[^\W\d_a-zß-ÿ]{2,}", fix, name)
    name = re.sub(r"\s*\(legally:.*?\)", "", name.replace("*", " ")).strip()
    name = re.sub(r"\s+", " ", name)
    if not name:
        return ""
    name = name[0].upper() + name[1:]                                  # "karin Roelofs"
    name = re.sub(r"(?<= )([a-zß-ÿ])(?=[^ ]*$)", lambda m: m.group(1).upper(), name)  # "De jongh"
    name = re.sub(r"(?<=[a-zß-ÿ]-)([a-zß-ÿ])(?=[a-zß-ÿ]{3})", lambda m: m.group(1).upper(), name)  # "Shalev-shwartz"
    return re.sub(r"\bO'([a-z])", lambda m: "O'" + m.group(1).upper(), name)


def fields(folder, grants):
    """CORDIS (EuroSciVoc) field labels at two levels, used exactly as CORDIS writes them."""
    names = {}
    for s in SETS:
        for r in table(read(folder, s, "euroSciVoc")):
            g = grants.get(r.get("projectID"))
            code, path = r["euroSciVocCode"].strip("/").split("/"), r["euroSciVocPath"].strip("/").split("/")
            if g is None or not path[0]:
                continue
            for n in (1, 2):
                if len(code) >= n and len(path) >= n:
                    k = "-".join(code[:n])
                    names[k] = path[n - 1]
                    g.setdefault("fields", set()).add(k)
    return names


def rank(rows, key):
    vals = [r[key] for r in rows if r[key] is not None]
    for r in rows:
        r[key + "_rank"] = None if r[key] is None else 1 + sum(v > r[key] for v in vals)
        r[key + "_tied"] = r[key] is not None and vals.count(r[key]) > 1


def write_csv(name, head, rows):
    with open(os.path.join(ROOT, "data", name), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cordis")
    ap.add_argument("--data-through", help="month the CORDIS files run to, e.g. 'November 2026'")
    a = ap.parse_args()
    folder = a.cordis
    if not folder:
        folder = tempfile.mkdtemp()
        for s in SETS:
            print("downloading", s)
            urllib.request.urlretrieve(URL % s, os.path.join(folder, "cordis-%sprojects-csv.zip" % s))
    merged = cfg("merged_records.json")
    unis, centers, skip = cfg("universities.json"), cfg("centers.json"), cfg("not_universities.json")
    grants, hosts = load(folder)
    field_names = fields(folder, grants)

    # Safety check: a broken download must never replace good data.
    old_path = os.path.join(ROOT, "data", "rankings.json")
    old = json.load(open(old_path, encoding="utf-8")) if os.path.exists(old_path) else None
    if old and len(grants) < old["grants"] * 0.99:
        sys.exit("STOP: %d grants now, %d before. Nothing was changed." % (len(grants), old["grants"]))

    held, name, act, land = defaultdict(set), {}, {}, {}
    for pid, org, nm, at, c in hosts:
        p = merged.get(org, org)
        held[p].add(pid)
        if org == p or p not in name:
            name[p] = nm
        if at == "HES" or p not in act:
            act[p] = at
        if c:
            land[p] = {"EL": "GR"}.get(c, c)
    review = []

    people = defaultdict(list)
    with open(os.path.join(ROOT, "config", "awardees.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            people[r["cordis_project"]].append((merged.get(r["host_id"], r["host_id"]), tidy(r["awardee"])))

    def awardee(i, p):
        """Winner's name; for a Synergy grant, only the winners at this host."""
        if grants[i]["type"] != "SyG":
            return ", ".join(dict.fromkeys(n for _, n in people[i] if n))
        return ", ".join(dict.fromkeys(n for h, n in people[i] if h == p and n))

    last = max(g["year"] for g in grants.values())
    first_recent = last - DECADE

    def listing(p):
        """Every grant of a host, newest first: [CORDIS id, acronym, type, call year, fields, awardee]."""
        return sorted(([i, grants[i]["acronym"], TYPES.index(grants[i]["type"]), grants[i]["year"], sorted(grants[i].get("fields", ())), awardee(i, p)] for i in held[p]), key=lambda x: (-x[3], x[1]))

    def ranking(members, names, floor):
        """Ranked rows of one list, the ones shown, and the years and fields of the rest (they only affect ranks)."""
        rows = []
        for p in members:
            u = names.get(p, {})
            c = u.get("country", land.get(p, ""))
            rows.append(dict(name=u.get("name", name[p].title()), country=c, kind=u.get("kind", ""), known=bool(u), id=p,
                             total=len(held[p]), recent=sum(grants[i]["year"] >= first_recent for i in held[p]), list=listing(p),
                             types={t: sum(grants[i]["type"] == t for i in held[p]) for t in TYPES}))
        rows.sort(key=lambda r: (-r["total"], r["name"]))
        rank(rows, "total")
        rank(rows, "recent")
        pool = [r for r in rows if r["total"] >= floor]
        return pool, [[[x[3], x[4], x[2]] for x in r["list"]] for r in rows if r not in pool]

    open_hosts = [p for p in held if p not in skip and land.get(p) not in OUTSIDE]
    pool, small = ranking([p for p in open_hosts if p in unis or act.get(p) == "HES" and p not in centers], unis, POOL)
    cpool, csmall = ranking([p for p in open_hosts if p in centers or act.get(p) not in ("HES", "PRC") and p not in unis], centers, POOL)
    top = [r for r in pool if r["total_rank"] <= TOP]
    review += ["New university, give it a name in config/universities.json: %s (%s), CORDIS %s, %d grants." % (r["name"], r["country"], r["id"], r["total"])
               for r in pool if not r["known"]]
    review += ["New research center, give it a name in config/centers.json, or list it in config/not_universities.json if it is a hospital: %s (%s), CORDIS %s, %d grants." % (r["name"], r["country"], r["id"], r["total"])
               for r in cpool if not r["known"]]
    review += ["Recorded as a company. If it is a research institute, add it to config/centers.json; if not, to config/not_universities.json: %s (%s), CORDIS %s, %d grants." % (name[p], land.get(p), p, len(held[p]))
               for p in open_hosts if act.get(p) == "PRC" and len(held[p]) >= 3 and p not in centers and p not in unis]
    # Countries: every grant counts once in each country with a host, hospitals and companies included.
    # The country is the one CORDIS records for the host, even if the university has moved since (CEU: Hungary, not Austria).
    nation, base = defaultdict(set), defaultdict(set)
    for pid, org, nm, at, c in hosts:
        c = {"EL": "GR"}.get(c, c) or land.get(merged.get(org, org), "")
        if not c:
            review.append("Host without a country: %s, CORDIS %s." % (nm, org))
        elif c not in OUTSIDE:
            nation[c].add(pid)
    for r in pool + cpool:
        base[r["country"]] |= held[r["id"]]
    people_in = cfg("population.json")["people"]
    review += ["No population for %s in config/population.json." % c for c in nation if c not in people_in and c != "UA"]
    nations = [dict(country=c, total=len(g), recent=sum(grants[i]["year"] >= first_recent for i in g), population=people_in.get(c),
                    per_million=round(len(g) / people_in[c] * 1e6, 1) if c in people_in else None) for c, g in nation.items()]
    rank(nations, "total")
    rank(nations, "per_million")
    nations.sort(key=lambda r: (-r["total"], r["country"]))
    other_grants = [[c, sorted([i, grants[i]["acronym"], TYPES.index(grants[i]["type"]), grants[i]["year"], sorted(grants[i].get("fields", ()))] for i in g)] for c, g in sorted((c, nation[c] - base[c]) for c in nation)]
    not_there = {c: sorted(base[c] - nation[c]) for c in base if base[c] - nation[c]}
    today = datetime.date.today()
    through = a.data_through or today.strftime("%B %Y")
    out = dict(updated=today.isoformat(), through=through, grants=len(grants), first=min(g["year"] for g in grants.values()), last=last, top_n=TOP, top_centers=TOP_CENTERS,
               pool=pool, centers=cpool, small_centers=csmall, nations=nations, other_grants=other_grants, not_there=not_there, field_names=field_names, tagged=sum("fields" in g for g in grants.values()), small=small)
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    json.dump(out, open(old_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    write_csv("european_universities.csv", ["rank", "university", "country", "erc_grants", *TYPES, "grants_%d_%d" % (first_recent, last)],
              [[r["total_rank"], r["name"], r["country"], r["total"], *[r["types"][t] for t in TYPES], r["recent"]] for r in pool])
    write_csv("european_research_centers.csv", ["rank", "research_center", "country", "kind", "erc_grants", *TYPES, "grants_%d_%d" % (first_recent, last)],
              [[r["total_rank"], r["name"], r["country"], r["kind"], r["total"], *[r["types"][t] for t in TYPES], r["recent"]] for r in cpool])
    write_csv("countries.csv", ["rank_total", "country", "erc_grants", "population", "grants_per_million", "rank_per_million", "grants_%d_%d" % (first_recent, last)],
              [[r["total_rank"], r["country"], r["total"], r["population"], r["per_million"], r["per_million_rank"], r["recent"]] for r in nations])
    with open(os.path.join(ROOT, "data", "review.md"), "w", encoding="utf-8") as f:
        f.write("# To check by hand (%s)\n\n" % today.isoformat() + ("".join("- %s\n" % x for x in review) or "Nothing new.\n"))
    print("%d grants, %d universities and %d research centers listed, %d items to review" % (len(grants), len(top), sum(r["total_rank"] <= TOP_CENTERS for r in cpool), len(review)))
    import build
    build.main()


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    main()
