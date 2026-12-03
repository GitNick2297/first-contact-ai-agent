"""Manual live test: send ONE studio summary e-mail via the configured provider.

Run from backend/:
    python scripts/send_test_summary_email.py [path/to/summary.md]

Without a path, the newest .md in data/requests/ is used. Sends to
STUDIO_NOTIFY_EMAIL (comma-separated list allowed). Prints only the message id or the error.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

from app.models.schemas import CollectedData  # noqa: E402
from app.services.email import EmailError, send_email  # noqa: E402
from app.services.studio_notify import compose_studio_email, recipients  # noqa: E402


def _pick_summary(argv: list[str]) -> Path:
    if len(argv) > 1:
        return Path(argv[1])
    base = Path(os.getenv("STORAGE_PATH", "data/requests"))
    files = sorted(base.glob("*.md"), key=lambda p: p.stat().st_mtime)
    if not files:
        sys.exit(f"No .md file found in {base}/ – pass a path explicitly.")
    return files[-1]


def main() -> int:
    load_dotenv()
    to = recipients()
    if not to:
        print("STUDIO_NOTIFY_EMAIL is not set in backend/.env")
        return 1

    path = _pick_summary(sys.argv)
    markdown = path.read_text(encoding="utf-8")
    mail = compose_studio_email(
        markdown, path.name, CollectedData(name=f"Testmail ({path.stem})")
    )

    try:
        message_id = send_email(
            to=to,
            subject=mail.subject,
            html=mail.html,
            text=mail.text,
            attachments=mail.attachments,
        )
    except EmailError as e:
        print(f"Sending failed: {e}")
        return 1

    print(f"Sent {path.name} – provider message id: {message_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
