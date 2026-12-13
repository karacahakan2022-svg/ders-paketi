"""Davet kredisi ve salt okunur örnek hafta paylaşımı.

Davet: her hocanın bir davet kodu vardır. Davet edilen hoca kodla hesap açar ve ilk haftasını
hazırlayınca ikisine de REWARD kredi yazılır (bir davet bir kez; davet eden en çok MAX_REWARDED ödül alır).
Paylaşım: hoca bir haftanın o anki sürümü için bağlantı üretir; bağlantıyı açan giriş yapmadan sayfaları
okur ve sunumun PDF'ini indirir. Anlatım notu, kaynak dosyaları ve kaynakça paylaşılmaz. Hoca bağlantıyı kapatabilir.
"""
from __future__ import annotations

import re
import secrets

from . import db

REWARD = 2
MAX_REWARDED = 10
_ALPHA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_code(n: int = 8) -> str:
    return "".join(secrets.choice(_ALPHA) for _ in range(n))


def invite_code(user_id: str) -> str:
    row = db.fetchone("select invite_code from public.app_users where id=%s", (user_id,))
    if row and row["invite_code"]:
        return row["invite_code"]
    for _ in range(5):
        code = new_code()
        r = db.execute("update public.app_users set invite_code=%s where id=%s and invite_code is null returning invite_code",
                       (code, user_id))
        if r:
            return r["invite_code"]
        row = db.fetchone("select invite_code from public.app_users where id=%s", (user_id,))
        if row and row["invite_code"]:
            return row["invite_code"]
    raise RuntimeError("davet kodu üretilemedi")


def invite_stats(user_id: str) -> dict:
    r = db.fetchone(
        """select count(*) as invited, count(rewarded_at) as rewarded from public.referrals where inviter_id=%s""", (user_id,))
    return {"code": invite_code(user_id), "invited": r["invited"], "rewarded": r["rewarded"],
            "credits_earned": r["rewarded"] * REWARD, "reward": REWARD, "max_rewarded": MAX_REWARDED}


def claim(user_id: str, code: str) -> str:
    """Davet kodunu yeni hesaba bağlar. Dönen: 'baglandi' ya da nedenini söyleyen kısa kod."""
    code = re.sub(r"[^A-Z0-9]", "", (code or "").upper())
    inviter = db.fetchone("select id::text from public.app_users where invite_code=%s", (code,)) if code else None
    if not inviter:
        return "kod_yok"
    if inviter["id"] == user_id:
        return "kendi_kodu"
    if db.fetchone("select 1 from public.week_drafts where owner_id=%s limit 1", (user_id,)):
        return "eski_hesap"                      # davet yalnız henüz hafta hazırlamamış yeni hesaba bağlanır
    r = db.execute(
        "insert into public.referrals(invitee_id, inviter_id) values (%s,%s) on conflict (invitee_id) do nothing returning invitee_id",
        (user_id, inviter["id"]))
    return "baglandi" if r else "zaten_bagli"


def reward_if_due(c, invitee_id: str) -> bool:
    """İlk hafta kaydedildiği işlemde (c) çağrılır; ödül bir kez yazılır."""
    r = c.execute(
        """update public.referrals set rewarded_at=now()
           where invitee_id=%s and rewarded_at is null
             and (select count(*) from public.referrals x where x.inviter_id = referrals.inviter_id and x.rewarded_at is not null) < %s
           returning inviter_id::text""", (invitee_id, MAX_REWARDED)).fetchone()
    if not r:
        return False
    for uid, ref in ((invitee_id, "davetle katıldınız"), (r["inviter_id"], "davet ettiğiniz hoca ilk haftasını hazırladı")):
        c.execute("insert into public.credit_ledger(owner_id, delta, reason, ref) values (%s,%s,'davet',%s)", (uid, REWARD, ref))
    return True


# --- Paylaşım -----------------------------------------------------------------------

def slides_from_md(md: str) -> list[dict]:
    """Kaynak dosyadan okunabilir sayfa listesi; anlatım notu ve kaynakça çıkar."""
    out = []
    for part in re.split(r"^## slide:\s*", md or "", flags=re.M)[1:]:
        lines = part.split("\n")
        title = lines[0].strip()
        s = {"title": title, "type": "blocks", "num": "", "subtitle": "", "lead": [], "blocks": [], "table": None}
        in_notes = False
        cur = None
        for ln in lines[1:]:
            if re.match(r"^notes:\s*\|", ln):
                in_notes = True
                continue
            if in_notes:
                if ln.startswith((" ", "\t")) or not ln.strip():
                    continue
                in_notes = False
            m = re.match(r"^(\w+):\s*(.*)$", ln)
            if m and not ln.startswith("- "):
                k, v = m.group(1), m.group(2).strip()
                if k == "type":
                    s["type"] = v
                elif k == "num":
                    s["num"] = v
                elif k == "subtitle":
                    s["subtitle"] = v
                elif k == "block":
                    cur = {"title": v, "items": []}
                    s["blocks"].append(cur)
                elif k in ("chart", "table", "figure"):
                    s["blocks"].append({"title": v.split("|")[-1].strip(), "items": [], "figure": True})
                    cur = None
                continue
            if ln.startswith("- "):
                (cur["items"] if cur else s["lead"]).append(ln[2:].strip())
        if s["type"] != "refs":
            out.append(s)
    return out


def create_share(course_id: str, owner_id: str, week: int, draft_id: str) -> dict:
    row = db.fetchone(
        "select token, created_at, views from public.week_shares where draft_id=%s and revoked_at is null", (draft_id,))
    if row:
        return row
    return db.execute(
        """insert into public.week_shares(token, course_id, owner_id, week, draft_id) values (%s,%s,%s,%s,%s)
           returning token, created_at, views""", (secrets.token_urlsafe(16), course_id, owner_id, week, draft_id))
