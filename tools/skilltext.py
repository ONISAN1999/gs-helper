import re

def _num(v, pct=False):
    if pct: v = v * 100
    v = round(v, 1)
    s = str(int(v)) if abs(v - round(v)) < 0.05 else ("%.1f" % v)
    return s + ("%" if pct else "")

def _stars(pts):
    """[[star,val],...] -> ค่าที่ดาว 1,2,3 (ต่อเส้นตรงระหว่างจุดที่ให้มา)"""
    pts = sorted(pts)
    out = []
    for s in (1, 2, 3):
        lo = [p for p in pts if p[0] <= s]; hi = [p for p in pts if p[0] >= s]
        if lo and hi:
            a, b = lo[-1], hi[0]
            out.append(a[1] if a[0] == b[0] else a[1] + (b[1] - a[1]) * (s - a[0]) / (b[0] - a[0]))
        else:
            out.append((lo or hi)[-1 if lo else 0][1])
    return out

def _join(vals, pct=False):
    t = [_num(v, pct) for v in vals]
    return t[0] if len(set(t)) == 1 else "/".join(t)

def skill_text(u):
    """ข้อความสกิลที่แทนค่าตัวเลขตามดาว 1/2/3 แล้ว ตัดแท็กออกหมด"""
    ab = u.get("ability") or {}
    d = ab.get("desc") or ""
    cv = dict(u.get("curveTable") or {}); cv.update(u.get("curveValues") or {})
    av = u.get("attributeValues") or {}
    def curve(m):
        row = re.search(r'row="([^"]+)"', m.group(0))
        pct = 'format="percent"' in m.group(0)
        pts = cv.get(row.group(1)) if row else None
        return _join(_stars(pts), pct) if pts else "?"
    def attr(m):
        k = re.search(r'attributeID="([^"]+)"', m.group(0))
        vals = av.get(k.group(1)) if k else None
        if not vals: return "?"
        pct = 'format="percent"' in m.group(0)
        return _join(vals[:3], pct)
    d = re.sub(r"<TFTCurveTable[^>]*/>", curve, d)
    d = re.sub(r"<TFTAttribute[^>]*/>", attr, d)
    d = re.sub(r"<[^>]+>", "", d).replace("\r", "")
    d = re.sub(r"[ \t]{2,}", " ", d); d = re.sub(r"\n{3,}", "\n\n", d)
    return (ab.get("name") or "").strip(), d.strip()
