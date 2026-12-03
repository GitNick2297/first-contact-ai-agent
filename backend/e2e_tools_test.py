"""Live check (real OpenAI + Cal.com calls): can the agent read availability and book via tools?

Creates a REAL booking and cancels it again. Run from backend/: python e2e_tools_test.py
"""

import logging
import os

import httpx
from dotenv import load_dotenv

load_dotenv()
logging.disable(logging.INFO)

from app.agents.flow import generate_bot_response  # noqa: E402

data = {
    "name": "Anna Sample",
    "contact_email": "anna.sample@example.com",
    "space_info": "18 sqm, open plan",
    "style_preference": "modern",
    "special_wishes": ["Kitchen Island"],
    "budget": "30,000 EUR",
}
history = [
    {"role": "assistant", "content": "All noted. Now just the consultation appointment."},
]

turn = generate_bot_response(
    "Which appointments do you have free over the next few days?", history, data
)
print("Clara:", turn.text[:400])
print("Booked while only querying:", turn.booking is not None, "(expected: False)\n")

history += [
    {"role": "user", "content": "Which appointments do you have free?"},
    {"role": "assistant", "content": turn.text},
]

turn2 = generate_bot_response(
    "The very first appointment you named works for me. Please book it for good.",
    history,
    data,
)
print("Clara:", turn2.text[:400])
print("Booking made:", turn2.booking is not None)

if turn2.booking:
    from app.services import calcom

    uid = turn2.booking.get("uid")
    booked_local = calcom.format_slot_de(turn2.booking["start"])
    first_free = calcom.format_slot_de(
        next(iter(calcom.get_available_slots(days_ahead=14).values()))[0]
    )
    print("booked   :", booked_local)
    print("uid:", uid)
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
    print("cancelled again:", r.status_code)
