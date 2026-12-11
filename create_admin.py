"""Create an admin account. Run it once, from the project folder:

    python -m create_admin --email admin@uni.edu

The password is asked for with a hidden prompt. For scripts, set ADMIN_PASSWORD in the environment
instead; it is read once and never stored anywhere but as a hash.
"""
import argparse
import getpass
import os
import sys

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

MIN_PASSWORD_LENGTH = 8


def _read_password() -> str:
    from_env = os.environ.get("ADMIN_PASSWORD")
    if from_env:
        return from_env
    if not sys.stdin.isatty():
        raise SystemExit("No terminal to prompt in: set ADMIN_PASSWORD in the environment instead.")
    password = getpass.getpass("Admin password: ")
    if password != getpass.getpass("Repeat password: "):
        raise SystemExit("Passwords do not match.")
    return password


def main(argv: list[str] | None = None, engine: Engine | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m create_admin", description="Create an admin account.")
    parser.add_argument("--email", required=True, help="Email the admin logs in with")
    args = parser.parse_args(argv)

    try:
        email = TypeAdapter(EmailStr).validate_python(args.email.strip()).lower()
    except ValidationError:
        print(f"Not a valid email address: {args.email}", file=sys.stderr)
        return 2

    password = _read_password()
    if not MIN_PASSWORD_LENGTH <= len(password) <= 128:
        print(f"The password must be {MIN_PASSWORD_LENGTH} to 128 characters long.", file=sys.stderr)
        return 2

    # Imported here so `--help` works even without APP_SECRET_KEY set.
    import database
    from models import User, utcnow
    from schemas import Role
    from security import hash_password

    engine = engine or database.engine
    database.create_db_and_tables(engine)
    with Session(engine) as session:
        if session.exec(select(User).where(User.email == email)).first() is not None:
            print(f"An account with email {email} already exists; nothing was changed.", file=sys.stderr)
            return 1
        user = User(email=email, hashed_password=hash_password(password), role=Role.ADMIN,
                    email_verified_at=utcnow())
        session.add(user)
        session.commit()
        session.refresh(user)
        print(f"Created admin {email} (user id {user.id}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
