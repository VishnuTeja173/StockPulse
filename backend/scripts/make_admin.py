"""Grant (or revoke) the admin role.  Usage:  python scripts/make_admin.py you@example.com [--revoke]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import models  # noqa: E402
from app.db.migrate import ensure_schema  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402


def main(argv):
    if not argv or argv[0].startswith("-"):
        print(__doc__)
        return 2
    email, role = argv[0].strip().lower(), ("user" if "--revoke" in argv else "admin")
    ensure_schema()
    db = SessionLocal()
    try:
        user = db.query(models.User).filter(models.User.email == email).first()
        if not user:
            print(f"No user with email {email}. Register in the app first.")
            return 1
        user.role = role
        db.commit()
        print(f"{email} is now '{role}'.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
