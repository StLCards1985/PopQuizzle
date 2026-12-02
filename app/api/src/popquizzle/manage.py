import argparse
import getpass
import sys

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from .main import AdminRecord, Credentials, SessionLocal, hash_password, initialize_database


def create_owner() -> int:
    initialize_database()
    with SessionLocal() as db:
        if db.query(AdminRecord).filter(AdminRecord.role == "owner").first():
            print("An owner already exists. Only the owner can add administrators.", file=sys.stderr)
            return 1
        username = input("Owner username: ")
        password = getpass.getpass("Owner password (12-128 characters): ")
        confirmation = getpass.getpass("Confirm password: ")
        if password != confirmation:
            print("Passwords do not match.", file=sys.stderr)
            return 1
        try:
            credentials = Credentials(username=username, password=password)
        except ValidationError:
            print("Username must be 3-32 letters, numbers, dots, underscores or hyphens; password must be 12-128 characters.", file=sys.stderr)
            return 1
        db.add(AdminRecord(username=credentials.username, password_hash=hash_password(credentials.password), role="owner"))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            print("An owner already exists or that username is in use.", file=sys.stderr)
            return 1
    print("Owner account created.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PopQuizzle local administration")
    parser.add_argument("command", choices=["create-owner"])
    parser.parse_args()
    raise SystemExit(create_owner())
