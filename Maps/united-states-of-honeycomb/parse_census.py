"""Census of Agriculture 2022 Table 21 PDFs (data/census/NN.pdf) -> data/colonies.json
{statefips: {"total": n, "counties": {name: n|None}}}  (None = suppressed (D))"""
import glob, json, os, re, pymupdf

H = os.path.dirname(os.path.abspath(__file__))
num = lambda s: None if s in ("(D)", "(Z)", "-") else int(s.replace(",", ""))
isnum = lambda s: re.fullmatch(r"[\d,]+|\(D\)|\(Z\)|-", s) is not None
out = {}
for f in sorted(glob.glob(os.path.join(H, "data/census/*.pdf"))):
    fips = os.path.basename(f)[:2]
    st = {"total": None, "counties": {}}
    on = False
    for page in pymupdf.open(f):
        rows = {}
        for x in page.get_text("words"):
            rows.setdefault(round(x[1]), []).append(x)
        for y in sorted(rows):
            r = sorted(rows[y], key=lambda x: x[0])
            txt = " ".join(x[4] for x in r)
            if txt.startswith("Table ") and "Colonies of Honey Bees" in txt:
                on = True
                continue
            if txt.startswith("Table "):
                on = False
            if not on:
                continue
            dots = [i for i, x in enumerate(r) if re.fullmatch(r"\.{5,}(2022)?", x[4])]
            if not dots:
                continue
            d = dots[0]
            name = " ".join(x[4] for x in r[:d])
            vals = [x[4] for x in r[d + 1:]]
            glued = r[d][4].endswith("2022")
            if glued or (vals and vals[0] == "2022"):  # state-total row: "2022 farms colonies ..."
                vals = vals if glued else vals[1:]
                if len(vals) > 1 and isnum(vals[1]) and st["total"] is None:
                    st["total"] = num(vals[1])
                continue
            if len(vals) >= 2 and isnum(vals[0]) and isnum(vals[1]):
                st["counties"][name] = num(vals[1])
    out[fips] = st
json.dump(out, open(os.path.join(H, "data/colonies.json"), "w"), indent=0)
tot = sum(s["total"] or 0 for s in out.values())
print(len(out), "states; US total", tot)
for k, s in out.items():
    c = s["counties"]
    d = sum(v is None for v in c.values())
    known = sum(v or 0 for v in c.values())
    print(k, s["total"], len(c), "counties", d, "suppressed", "known", known)
