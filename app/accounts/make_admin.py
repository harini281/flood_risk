"""Make an existing account an administrator, or stop it being one. Run on the server only:

    docker compose exec api python -m app.accounts.make_admin you@example.com
    docker compose exec api python -m app.accounts.make_admin you@example.com --remove

There is no web page or API for this, so nobody can make themselves an admin.
"""

import argparse
import asyncio
import sys

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import SessionLocal, engine
from app.db_models import User


async def set_admin(db: AsyncSession, email: str, admin: bool) -> str | None:
    """Returns what is wrong, or None when it worked."""
    user = (await db.execute(select(User).where(User.email == email.strip().lower()))).scalar_one_or_none()
    if user is None:
        return "No account has that email address. Sign up in the dashboard first."
    if admin and user.email_verified_at is None:
        return "That account has not confirmed its email address yet. Open the link in the email first."
    user.is_admin = admin
    await db.commit()
    return None


async def _main() -> int:
    parser = argparse.ArgumentParser(description="Make an account an administrator.")
    parser.add_argument("email")
    parser.add_argument("--remove", action="store_true", help="take admin access away")
    args = parser.parse_args()
    async with SessionLocal() as db:
        problem = await set_admin(db, args.email, not args.remove)
    await engine.dispose()
    print(problem or ("Admin access removed." if args.remove else "Done. This account is now an administrator."))
    return 1 if problem else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main()))
