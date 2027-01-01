#!/usr/bin/env python3
"""Write index.html from data/rankings.json and scripts/template.html."""
import base64, json, os
from datetime import date
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    d = json.load(open(os.path.join(ROOT, "data", "rankings.json"), encoding="utf-8"))
    html = open(os.path.join(ROOT, "scripts", "template.html"), encoding="utf-8").read()
    faces = ""
    for name, rng in (("latin-ext", "U+0100-02FF,U+1E00-1EFF,U+20A0-20CF"), ("latin", "U+0000-00FF,U+2000-206F,U+2122,U+2212")):
        path = os.path.join(ROOT, "fonts", "commissioner-%s.woff2" % name)
        if os.path.exists(path):
            faces += "@font-face{font-family:Commissioner;font-weight:100 900;font-display:swap;src:url(data:font/woff2;base64,%s) format('woff2');unicode-range:%s}\n" % (
                base64.b64encode(open(path, "rb").read()).decode(), rng)
    html = html.replace("__FONT__", faces)
    u = date.fromisoformat(d["updated"])
    html = html.replace("__UPDATED__", u.strftime("%B ") + "%d, %d" % (u.day, u.year)).replace("__THROUGH__", d["through"])
    html = html.replace("__TAGGED__", "%d%%" % round(100 * d["tagged"] / d["grants"])).replace("__FIRST__", str(d["first"])).replace("__GRANTS__", format(d["grants"], ","))
    slim = {k: d[k] for k in ("first", "last", "top_n", "top_centers")}
    names = d["field_names"]
    order = sorted(names, key=lambda k: (names[k.split("-")[0]], "-" in k, names[k]))
    slim["fields"] = [[k, names[k]] for k in order]
    code = lambda ks: [order.index(k) for k in ks]
    rest = lambda l: [[[x[0], code(x[1])] + list(x[2:]) for x in w] for w in l]
    slim["small"], slim["small_centers"] = rest(d["small"]), rest(d["small_centers"])
    row = lambda r: [r["name"], r["country"], [g[:4] + [code(g[4])] + ([g[5]] if g[5] else []) for g in r["list"]], r["kind"]]
    slim["pool"], slim["centers"] = [row(r) for r in d["pool"]], [row(r) for r in d["centers"]]
    slim["people"] = {r["country"]: r["population"] for r in d["nations"]}
    slim["not_there"] = d["not_there"]
    slim["other"] = [[c, [g[:4] + [code(g[4])] for g in l]] for c, l in d["other_grants"]]
    html = html.replace("__DATA__", json.dumps(slim, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"))
    open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8").write(html)
    print("built index.html")


if __name__ == "__main__":
    main()
