"""Create the example SQLite database and load it with sample IT-helpdesk FAQ data.

Idempotent: drops and recreates the table each run. The .db file is gitignored.
Run: python init_db.py
"""

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "helpdesk.db"

SAMPLE_DOCS = [
    ("VPN", "To connect to the company VPN, install the GlobalConnect client, sign in with your "
            "employee email, and approve the push notification on your phone. The VPN server "
            "address is vpn.acme-corp.example."),
    ("Password reset", "Passwords expire every 90 days. To reset yours, visit "
                       "https://id.acme-corp.example/reset and verify with your authenticator app. "
                       "Passwords must be at least 14 characters and cannot reuse your last 5."),
    ("Wi-Fi", "The office Wi-Fi network is ACME-Secure for employees and ACME-Guest for visitors. "
              "The guest password rotates every Monday and is posted at the front desk."),
    ("Printers", "Printers on floors 2 and 3 are named PRINT-2A and PRINT-3B. Install them from "
                 "Self Service > Printers. For toner or paper jams, email facilities@acme-corp.example."),
    ("Laptop refresh", "Laptops are replaced every 36 months. Your manager submits a hardware request "
                       "in the IT portal; delivery takes about 5 business days."),
    ("Support hours", "The IT helpdesk is open Monday to Friday, 8am to 6pm Eastern. After-hours "
                      "emergencies (outages, security incidents) go to the on-call line at ext. 5555."),
    ("Software requests", "Request new software through the IT portal under Catalog > Software. "
                          "Standard apps (Slack, Zoom, Office) are auto-approved; anything else "
                          "needs manager and security approval, usually within 3 business days."),
    ("Lost or stolen device", "If a laptop or phone is lost or stolen, report it immediately to "
                              "security@acme-corp.example and the helpdesk so the device can be "
                              "remotely locked and wiped."),
]


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DROP TABLE IF EXISTS documents")
    conn.execute(
        "CREATE TABLE documents (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, content TEXT NOT NULL)"
    )
    conn.executemany("INSERT INTO documents (title, content) VALUES (?, ?)", SAMPLE_DOCS)
    conn.commit()
    conn.close()
    print(f"Created {DB_PATH} with {len(SAMPLE_DOCS)} documents.")


if __name__ == "__main__":
    main()
