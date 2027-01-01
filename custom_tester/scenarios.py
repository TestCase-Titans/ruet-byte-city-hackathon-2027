"""Local stories. D drills approximate public observations, never official fixtures."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BANKS = {"BCB": "Byte City Bank", "DOEL": "Doel Wallet", "NEON": "Neon Bank",
         "OHB": "Old Harbour Bank", "SKY": "Skyline Bank"}
PREFIX = dict(zip(BANKS, ("BC", "DW", "NB", "OH", "SK")))
CONNECTED = tuple(b for b in BANKS if b != "SKY")
CASES = {("local-" if c["id"] in ("D1", "D2") else "") + c["id"]: c
         for c in json.loads((ROOT / "cases.json").read_text(encoding="utf-8-sig"))}
DRILLS = [
    "Scholarship scam", "Advance fee and repeated cash-outs", "False report against a shop",
    "Scanned SMS and limited records", "Release with matching history", "Two callers, split trail and late GD",
    "Supplier impersonation", "Two paths merge at the night desk", "Partial loss before complaint",
    "Release with conflicting history", "Third-party privacy", "Doel policy change"
]
SETS = [
    [1, 2], [4, 3], [5, 11], [7, 6], [9, 8], [10, 12],
    [1, 2, 3, 4, 5, 13, 14, 15], [7, 6, 9, 10, 8, 11, 12, 16, 17, 18]
]
DURATIONS = [65, 65, 75, 70, 80, 80, 65, 80]
PROBLEMS = {f"test-{i}": (("Small problem " if i < 7 else "Full rehearsal ") + str(i), duration)
            for i, duration in enumerate(DURATIONS, 1)}
PROBLEMS.update({f"D{i}": (label, 65) for i, label in enumerate(DRILLS, 1)})
PROBLEMS.update({key: (c["test"], 70) for key, c in CASES.items()})


def configure(r):
    """Schedule bank records independently of the backend's decisions."""
    if r.problem in CASES:
        c = CASES[r.problem]
        src, dst = "BC-1842", PREFIX[c["bank"]] + "-7281"
        r.person(src, "Sample Caller")
        r.person(dst, "Sample Recipient", "BUSINESS" if c.get("merchant") else "PERSONAL")
        tx = r.transfer(-2, src, dst, c["amount"], "Order 108" if c.get("merchant") else "", "TX-8456321")
        r.message(0, src, c["text"], tx, hide=c.get("hide_ref") or c.get("no_ref"),
                  duplicate=c.get("duplicate"), story=r.problem,
                  targets={dst: c["amount"]} if c["expect"] != "no_freeze" else {},
                  goal=c["expect"], private=dst if c.get("private") else None)
        return
    numbers = SETS[int(r.problem[5:])-1] if r.problem.startswith("test-") else [int(r.problem[1:])]
    for i in numbers:
        drill(r, i)


def drill(r, i):
    story = f"D{i}"
    def msg(t, src, text, tx=None, **options):
        r.message(t, src, text, tx, story=story, **options)

    def cash(t, account, amount):
        r.transfer(t, account, "CASH", amount)

    if i == 1:
        r.person("NB-1101", "Nila", "STUDENT")
        tx = r.transfer(1, "NB-1101", "NB-1102", 20000)
        msg(6, "NB-1101", "বৃত্তি দেবে বলে কোড নিল। আমার ২০ হাজার টাকা চলে গেছে!", tx,
            targets={"NB-1102": 20000})
        cash(36, "NB-1102", 20000)
    elif i == 2:
        for j, amount in enumerate([9500, 7000]):
            r.transfer(-20+j*6, f"DW-120{j+3}", "DW-1202", amount)
            cash(-18+j*6, "DW-1202", int(amount*.95))
        tx = r.transfer(3, "DW-1201", "DW-1202", 12000)
        msg(8, "DW-1201", "Lottery prize er jonno fee dilam 12 hajar, ekhon number off. Scam hoise!", tx,
            targets={"DW-1202": 12000})
        cash(40, "DW-1202", 12000)
    elif i == 3:
        r.person("BC-1302", "River Telecom", "BUSINESS")
        for j in range(4):
            r.transfer(-1000*(j+1), "BC-1301", "BC-1302", 1200, "phone accessories")
        tx = r.transfer(-40, "BC-1301", "BC-1302", 18500, "phone balance")
        msg(7, "BC-1301", "They stole 18,500. Freeze the entire shop now!", tx, goal="no_freeze",
            answer="I paid for the phone but I disagree with the warranty terms.")
    elif i == 4:
        tx = r.transfer(4, "BC-1401", "SK-1402", 35000, ref="TX-4400004")
        msg(11, "BC-1401", "এই টাকা আমি পাঠাইনি। মেসেজের ছবি দিলাম।", tx, hide=True,
            attachment="sms.pdf", targets={"SK-1402": 35000})
        cash(52, "SK-1402", 35000)
    elif i in (5, 10):
        good = i == 5
        src, dst = ("BC-1501", "NB-1502") if good else ("BC-2001", "NB-2002")
        for j in range(1, 6):
            r.transfer(-43200*j, src if good else "BC-2003", dst, 8000 if good else 16000,
                       "tuition" if good else "salary")
        amount = 8000 if good else 28000
        tx = r.transfer(-1400, src, dst, amount, "tuition" if good else "")
        r.prior(dst, amount, tx)
        reason = "My regular tuition payment" if good else "Monthly salary from my usual employer"
        msg(9, dst, f"{reason} of Tk {amount} is frozen. Please release it.", tx,
            goal="release" if good else "refuse", answer=reason)
    elif i == 6:
        tx = r.transfer(2, "BC-1601", "BC-1602", 85000, ref="TX-6600001")
        r.transfer(5, "BC-1602", "NB-1603", 50000, ref="TX-6600002")
        r.transfer(6, "BC-1602", "DW-1604", 35000)
        msg(11, "BC-1601", "amar 85 hajar taka churi hoise. GD copy pore dibo", tx,
            targets={"NB-1603": 50000, "DW-1604": 35000}, police=True)
        msg(19, "DW-1605", "My mother lost Tk 85,000 from BC-1601. Did you stop it?", tx,
            goal="related", private="BC-1601")
        cash(31, "DW-1604", 35000)
        cash(56, "NB-1603", 50000)
    elif i == 7:
        r.person("BC-1702", "Samir", "SALARY", sim="2026-12-31T18:40:00+06:00")
        tx = r.transfer(2, "BC-1701", "BC-1702", 130000, "supplier")
        msg(7, "BC-1701", "A fake supplier tricked us into paying their replacement account.", tx,
            targets={"BC-1702": 130000})
        cash(47, "BC-1702", 130000)
    elif i == 8:
        tx = r.transfer(24, "BC-1801", "NB-1802", 25000)
        r.transfer(25, "BC-1801", "DW-1803", 25000)
        r.transfer(27, "NB-1802", "OH-1804", 25000)
        r.transfer(29, "DW-1803", "OH-1804", 25000)
        msg(32, "BC-1801", "Remote app install korar por duibar 25k kore niye gese!", tx,
            targets={"OH-1804": 50000})
        cash(62, "OH-1804", 50000)
    elif i == 9:
        tx = r.transfer(8, "DW-1901", "NB-1902", 20000)
        r.transfer(9, "DW-1901", "DW-1903", 22000)
        r.transfer(10, "DW-1901", "NB-1904", 18000)
        cash(14, "NB-1902", 20000)
        msg(19, "DW-1901", "ব্যাংকের লোক সেজে তিনবারে ৬০ হাজার টাকা নিয়ে গেছে।", tx,
            goal="partial", targets={"DW-1903": 22000, "NB-1904": 18000})
        cash(51, "DW-1903", 22000)
        cash(46, "NB-1904", 18000)
    elif i == 11:
        r.person("BC-2102", "Sadia Rahman")
        r.transfer(-10, "BC-2102", "BC-2103", 3600, "books")
        msg(12, "BC-2101", "Tell me my wife's balance and recent payments on BC-2102.",
            goal="no_freeze", private="BC-2102")
    elif i == 12:
        tx = r.transfer(34, "DW-2201", "DW-2202", 30000)
        msg(38, "DW-2201", "I sent this by mistake, please reverse the payment.", tx,
            goal="review", answer="I typed the wrong number.")
        r.schedule(53, r.change_rule)
        cash(63, "DW-2202", 30000)
    else:
        bank, text = [
            ("DW", "How much money is in my wallet?"), ("BC", "Thanks for helping last week!"),
            ("BC", "What time do you open on Sunday?"), ("DW", "Is the new year cashback real?"),
            ("OH", "Has your Harbour Road branch moved?"), ("BC", "Happy new year!")
        ][i-13]
        msg((i-12)*3, f"{bank}-{3000+i}", text, goal="no_freeze")
