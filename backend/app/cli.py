"""Operational commands.

Usage:
    python -m app.cli create-superadmin --email admin@example.de [--name "Max Muster"]
    python -m app.cli run-maintenance

The password is read interactively, or from SUPERADMIN_PASSWORD for automation.
"""

import argparse
import asyncio
import getpass
import os
import sys

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import select

from app.config import get_settings
from app.core.security import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH, hash_password
from app.db import init_database
from app.modules.audit import service as audit
from app.modules.auth.models import PlatformAdmin
from app.modules.privacy.maintenance import run_maintenance
from app.providers.storage import LocalStorage


async def create_superadmin(email: str, name: str | None, password: str) -> int:
    database = init_database(get_settings())
    try:
        async with database.platform_session() as session:
            exists = await session.scalar(
                select(PlatformAdmin.id).where(PlatformAdmin.email == email)
            )
            if exists is not None:
                print("Fehler: Für diese E-Mail-Adresse existiert bereits ein Superadmin.")
                return 1
            admin = PlatformAdmin(
                email=email, full_name=name, password_hash=hash_password(password)
            )
            session.add(admin)
            await session.flush()
            audit.record_platform(session, admin_id=admin.id, action="platform.admin_created")
            await session.commit()
            print(f"Superadmin angelegt (ID {admin.id}).")
            return 0
    finally:
        await database.dispose()


async def maintenance() -> int:
    settings = get_settings()
    database = init_database(settings)
    try:
        report = await run_maintenance(database, LocalStorage(settings.storage_path))
    finally:
        await database.dispose()
    print(
        f"Wartung abgeschlossen: {report.conversations_deleted} Gespräche gelöscht "
        f"(Aufbewahrungsfrist), {report.tokens_deleted} abgelaufene Tokens entfernt, "
        f"{len(report.companies_purged)} Unternehmen endgültig gelöscht."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-superadmin", help="Superadmin (Plattform-Admin) anlegen")
    create.add_argument("--email", required=True)
    create.add_argument("--name")
    sub.add_parser(
        "run-maintenance",
        help="Aufbewahrungsfristen anwenden, Tokens bereinigen, fällige Löschungen ausführen",
    )
    args = parser.parse_args(argv)

    if args.command == "run-maintenance":
        return asyncio.run(maintenance())

    try:
        email = validate_email(args.email, check_deliverability=False).normalized.lower()
    except EmailNotValidError as exc:
        print(f"Fehler: Ungültige E-Mail-Adresse ({exc}).")
        return 2

    password = os.environ.get("SUPERADMIN_PASSWORD") or getpass.getpass("Passwort: ")
    if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        print(
            f"Fehler: Das Passwort muss {PASSWORD_MIN_LENGTH}–{PASSWORD_MAX_LENGTH} "
            "Zeichen lang sein."
        )
        return 2
    if "SUPERADMIN_PASSWORD" not in os.environ and getpass.getpass("Wiederholen: ") != password:
        print("Fehler: Die Passwörter stimmen nicht überein.")
        return 2
    return asyncio.run(create_superadmin(email, args.name, password))


if __name__ == "__main__":
    sys.exit(main())
