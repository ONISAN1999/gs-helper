#!/usr/bin/env python3
"""
ดึงข้อมูลเซ็ตปัจจุบัน (ยูนิต / เผ่า / ไอเทม) แล้วเขียนลง data/set.json

ที่มาของข้อมูล — ตั้งแต่เซ็ต 19 เป็นต้นมา CommunityDragon ไม่อัปเดตไฟล์
cdragon/tft/en_us.json แล้ว (ค้างอยู่ที่เซ็ต 18) จึงเปลี่ยนมาใช้:

  * ยูนิต + เผ่า  : MetaTFT latest_cluster_info (unit_lookup / trait_lookup)
                    มีชื่อโชว์ ราคา เผ่า และระดับที่เผ่าติด ครบและตรงเซ็ตล่าสุด
  * ไอเทม        : Riot Data Dragon (tft-item.json) ของแพตช์ล่าสุด
  * สูตรปั้นไอเทม : CommunityDragon (ไอเทมหลักยังใช้ id เดิม สูตรจึงยังตรง)

ถ้าแหล่งไหนล่ม สคริปต์จะโยน error ให้ workflow เห็น แล้วไฟล์เดิมใน repo
จะยังอยู่ แอปก็ยังใช้ชุดที่ฝังมาในตัวได้
"""

import json, os, re, datetime, urllib.request
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from skilltext import skill_text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data")
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")

CLUSTER = "https://api-hc.metatft.com/tft-comps-api/latest_cluster_info"
DD_VERS = "https://ddragon.leagueoflegends.com/api/versions.json"
CDRAGON = "https://raw.communitydragon.org/latest/cdragon/tft/en_us.json"

MCHAMP = "https://cdn.metatft.com/file/metatft/champions/"
MTRAIT = "https://cdn.metatft.com/file/metatft/traits/"


def now():
    return (datetime.datetime.now(datetime.timezone.utc)
            .isoformat(timespec="seconds").replace("+00:00", "Z"))


def get(url, timeout=180):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/json,text/html,*/*",
        "Accept-Language": "en-US,en;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def jget(url, timeout=180):
    return json.loads(get(url, timeout))


# ---------- ยูนิต + เผ่า (MetaTFT) ----------

LOOK_RECIPE = {}      # สูตรปั้นจาก lookup ของ MetaTFT (เติมตอนอ่านยูนิต)


def build_units_traits():
    info = jget(CLUSTER)
    det = info["cluster_info"]["cluster_details"]
    tft_set = det.get("tft_set") or info.get("tft_set") or ""
    num = int(re.sub(r"\D", "", tft_set) or 0)

    ul = det.get("unit_lookup") or {}
    tl = det.get("trait_lookup") or {}

    # ยูนิตของเซ็ตนี้ใช้ id แบบ DA_Jhin19 / DA_19_Ahri เท่านั้น
    # ที่ต้องกรองเข้มเพราะ unit_lookup มีร่างแปลง (DA_Nidalee19_Cougar),
    # ร่างจากพลังเสริม (DA_Elise19_HeroAugment_Override) และยูนิตเซ็ตเก่าปนอยู่
    ok_id = re.compile(r"^DA_\w*19$|^DA_19_\w+$")
    units, seen = [], set()
    for key, u in ul.items():
        api = u.get("apiName") or key
        name, cost = u.get("name"), u.get("unit_cost")
        traits = [t for t in (u.get("traits") or []) if t]
        if not name or not cost or not traits:
            continue
        if not ok_id.match(api) or api in seen:
            continue
        seen.add(api)
        asset = (u.get("assetName") or api)
        units.append({
            "id": api,
            "name": name,
            "cost": int(cost),
            "traits": traits,
            "icon": MCHAMP + asset.lower() + ".png",
        })

    # ยูนิตที่มีแต่ร่างพัฒนา (Seraphine: Indie → Rising Star → Superstar) ไม่มี id แบบปกติเลย
    # ถ้าชื่อนั้นยังไม่มีในรายการ ให้หยิบร่างที่ถูกที่สุดมาเป็นตัวแทน
    have = {u["name"] for u in units}
    extra = {}
    for key, u in ul.items():
        api = u.get("apiName") or key
        asset = u.get("assetName") or api
        name, cost = u.get("name"), u.get("unit_cost")
        traits = [t for t in (u.get("traits") or []) if t]
        if not name or not cost or not traits or name in have:
            continue
        if "19" not in api + asset or re.search(r"HeroAugment|Override|Cougar", api + asset, re.I):
            continue
        old_u = extra.get(name)
        if not old_u or int(cost) < old_u["cost"]:
            extra[name] = {"id": api, "name": name, "cost": int(cost), "traits": traits,
                           "icon": MCHAMP + asset.lower() + ".png"}
    units.extend(extra.values())

    # ยูนิตชื่อซ้ำ (ร่างแปลง) เอาตัวที่ราคาถูกสุดไว้ตัวเดียว
    by_name = {}
    for u in units:
        old = by_name.get(u["name"])
        if not old or u["cost"] < old["cost"]:
            by_name[u["name"]] = u
    units = list(by_name.values())

    # เผ่าจริงของเซ็ตนี้ใช้ id แบบ DA_Arcanist19 ส่วน DA_xxx19_UniqueTrait
    # คือสกิลเฉพาะตัวของยูนิต ไม่ใช่เผ่าที่นับจำนวนบนกระดาน
    ok_tr = re.compile(r"^DA_\w+19$")
    traits, tseen = [], set()
    for key, t in tl.items():
        name = t.get("name")
        api = t.get("apiName") or key
        if not name or not ok_tr.match(api) or api in tseen:
            continue
        tseen.add(api)
        tiers = sorted({int(l["num"]) for l in (t.get("levels") or [])
                        if isinstance(l.get("num"), int)})
        traits.append({
            "id": api, "name": name, "desc": "",
            "tiers": tiers,
            "icon": MTRAIT + api.lower() + ".png",
        })

    # เงื่อนไขปลดล็อกยูนิต (ข้อความภาษาไทย) จากตาราง lookup ของ MetaTFT
    try:
        look = jget("https://data.metatft.com/lookups/TFTSet%d_latest_th_th.json" % num)
        cond = {}
        for x in look.get("units") or []:
            k = x.get("unlock") or {}
            t = re.sub(r"<[^>]+>", "", k.get("manual_conditions") or "").strip()
            nm = re.sub(r"\s*\(.*\)$", "", x.get("name") or "")
            if not t or not nm:
                continue
            e = {"t": t}
            if k.get("levelRequired"):
                e["lv"] = k["levelRequired"]
            if e not in cond.setdefault(nm, []):
                cond[nm].append(e)
        for u in units:
            if u["name"] in cond:
                u["unlock"] = cond[u["name"]]
        print("ยูนิตที่ต้องปลดล็อก %d ตัว" % len(cond))
        # ชื่อสกิล + คำอธิบายภาษาไทย (แทนค่าตัวเลขตามดาว 1/2/3 แล้ว)
        skills = {}
        for x in look.get("units") or []:
            nm = re.sub(r"\s*\(.*\)$", "", x.get("name") or "")
            sn, sd = skill_text(x)
            if nm and sn and nm not in skills:
                skills[nm] = (sn, sd)
        for u in units:
            if u["name"] in skills:
                u["skill"], u["skillDesc"] = skills[u["name"]]
        # รหัสยูนิตสำหรับ "นำเข้ารหัสทีม" ในเกม
        codes = {}
        for x in look.get("units") or []:
            nm = re.sub(r"\s*\(.*\)$", "", x.get("name") or "")
            api = x.get("apiName") or ""
            if x.get("code") and nm and nm not in codes and "19" in api \
                    and not re.search(r"HeroAugment|Override|Cougar", api):
                codes[nm] = x["code"]
        for u in units:
            if u["name"] in codes:
                u["code"] = codes[u["name"]]
        # สูตรปั้นตราเผ่าของเซ็ตนี้ (CommunityDragon ไม่มี)
        for it in look.get("items") or []:
            comp = it.get("composition") or []
            if it.get("apiName") and len(comp) == 2:
                LOOK_RECIPE[it["apiName"]] = comp
        print("สกิล %d ตัว · สูตรจาก lookup %d ชิ้น" % (len(skills), len(LOOK_RECIPE)))
    except Exception as e:
        print("เตือน: อ่านเงื่อนไขปลดล็อกไม่ได้:", e)

    return num, sorted(units, key=lambda u: (u["cost"], u["name"])), traits


# ---------- ไอเทม (Data Dragon + สูตรจาก CommunityDragon) ----------

def build_items():
    ver = jget(DD_VERS)[0]
    dd = jget("https://ddragon.leagueoflegends.com/cdn/%s/data/en_US/tft-item.json" % ver)
    img = "https://ddragon.leagueoflegends.com/cdn/%s/img/tft-item/" % ver

    # สูตรปั้น: ไอเทมหลักยังใช้ id เดิม (DA_InfinityEdge ฯลฯ) สูตรจาก CommunityDragon จึงยังใช้ได้
    recipe = {}
    try:
        cdr = jget(CDRAGON)
        for i in cdr.get("items", []):
            api = i.get("apiName")
            comp = i.get("composition") or []
            if api and len(comp) == 2:
                recipe[api] = comp
    except Exception as e:          # แหล่งสูตรล่มก็ยังส่งรายการไอเทมได้
        print("เตือน: อ่านสูตรปั้นจาก CommunityDragon ไม่ได้:", e)

    skip = re.compile(r"Radiant|_Consumable_|QuestItem|DangerousItem|UniqueItem|Ornn|Support_", re.I)
    out = []
    for iid, it in (dd.get("data") or {}).items():
        name = it.get("name")
        if not name or not iid.startswith("DA_"):
            continue
        if skip.search(iid):
            continue
        if iid.startswith("DA_Component_"):
            kind = "component"
        elif iid.startswith("DA_Artifact_"):
            kind = "artifact"
        elif re.search(r"emblem", name, re.I):
            kind = "emblem"
        else:
            if len(recipe.get(iid) or []) != 2:
                continue            # ไม่ใช่ไอเทมปั้นได้ ข้ามไป
            kind = "core"
        icon = (it.get("image") or {}).get("full") or (iid + ".png")
        out.append({"id": iid, "name": name, "kind": kind,
                    "from": recipe.get(iid) or LOOK_RECIPE.get(iid) or [], "desc": "",
                    "icon": img + icon})
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    num, units, traits = build_units_traits()
    items = build_items()

    kinds = {}
    for i in items:
        kinds[i["kind"]] = kinds.get(i["kind"], 0) + 1
    print("เซ็ต %s · ยูนิต %d · เผ่า %d · ไอเทม %d %s"
          % (num, len(units), len(traits), len(items), kinds))

    if len(units) < 40 or len(traits) < 15 or len(items) < 40:
        raise RuntimeError("ข้อมูลที่ได้น้อยเกินไป ไม่เขียนทับไฟล์เดิม")

    data = {"set": num, "fetchedAt": now(),
            "units": units, "traits": traits, "items": items}
    with open(os.path.join(OUT, "set.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))

    with open(os.path.join(OUT, "status.json"), "w", encoding="utf-8") as f:
        json.dump({"set": num, "units": len(units), "traits": len(traits),
                   "items": len(items), "fetchedAt": now()}, f, ensure_ascii=False)


if __name__ == "__main__":
    main()
