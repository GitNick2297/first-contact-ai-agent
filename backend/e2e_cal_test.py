"""Live end-to-end check of the Cal.com booking path against a running backend.

Creates a REAL booking and cancels it again. Run from backend/: python e2e_cal_test.py
"""

import os
import sys

import httpx
from dotenv import load_dotenv

load_dotenv()
BASE = os.getenv("API_BASE", "http://127.0.0.1:8010")
c = httpx.Client(base_url=BASE, timeout=120)


def step(label, response):
    ok = response.status_code < 400
    print(f"[{'OK ' if ok else 'ERR'}] {label} -> {response.status_code}")
    if not ok:
        print("     ", response.text[:400])
        sys.exit(1)
    return response.json()


slots = step("GET /api/chat/slots", c.get("/api/chat/slots", params={"days": 10}))
day = sorted(slots["slots"])[-1]
chosen = slots["slots"][day][-1]

sys.path.insert(0, ".")
from app.services import calcom  # noqa: E402

chosen_label = calcom.format_slot_de(chosen)
print(f"      Time zone {slots['time_zone']}, {slots['duration_minutes']} min, chosen: {chosen_label}")

session = step("POST /api/chat/new-session", c.post("/api/chat/new-session", json={"mode": "text"}))
sid = session["session_id"]

# Booking must be refused until name + e-mail are known
r = c.post("/api/chat/book", json={"session_id": sid, "start": chosen})
print(f"[{'OK ' if r.status_code == 400 else 'ERR'}] Booking without contact details rejected -> {r.status_code}")
if r.status_code != 400:
    sys.exit(1)

turns = [
    "Hello, my name is Anna Sample.",
    "The room is about 18 square metres and open to the living room.",
    "I like it modern and handleless.",
    "A kitchen island and plenty of storage would be great.",
    "My budget is around 30000 euros.",
    "My e-mail is anna.sample@example.com",
]
for text in turns:
    res = step(f"Chat: {text[:38]}…", c.post("/api/chat/message", json={"session_id": sid, "message": text}))
    guided = res.get("guided_inputs")
    print(f"      Progress {res['progress']}% | guided={guided['input_type'] if guided else '-'}")

data = res["collected_data"]
print(f"      Captured: name={data['name']!r} email={data['contact_email']!r}")

booked = step("POST /api/chat/book", c.post("/api/chat/book", json={"session_id": sid, "start": chosen}))
print("      Clara:", booked["response"])
print(f"      Progress {booked['progress']}% | uid={booked['booking']['uid']}")

if booked["progress"] < 100:
    print("[ERR] Progress does not reach 100%")
    sys.exit(1)

if booked["booking"]["display"] != chosen_label:
    print(f"[ERR] Booked {booked['booking']['display']!r}, but chosen was {chosen_label!r}")
    sys.exit(1)
print(f"[OK ] Booked time matches the chosen one: {chosen_label}")

# Clean up so the real calendar stays untouched
uid = booked["booking"]["uid"]
r = httpx.post(
    f"{os.getenv('CAL_API_URL')}/v2/bookings/{uid}/cancel",
    headers={
        "Authorization": f"Bearer {os.getenv('CAL_API_KEY')}",
        "cal-api-version": "2024-08-13",
        "Content-Type": "application/json",
    },
    json={"cancellationReason": "Automated integration test"},
    timeout=30,
)
print(f"[{'OK ' if r.status_code == 200 else 'ERR'}] Test appointment cancelled again -> {r.status_code}")
