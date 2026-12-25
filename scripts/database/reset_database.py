"""Explicitly rebuild the configured PostgreSQL database and load its seeds."""

from __future__ import annotations

from argparse import ArgumentParser
import os
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

from database_sql import BASE_DATA_FILES, DEMO_DATA_FILES, RESET_FILE, SCHEMA_FILES


ROOT_DIR = Path(__file__).resolve().parents[2]


def database_connection() -> dict | str:
    app_env = os.getenv("APP_ENV") or "development"
    env_path = ROOT_DIR / (".env" if app_env == "development" else f".env.{app_env}")
    load_dotenv(os.getenv("ENV_FILE") or env_path)
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return database_url.replace("postgresql+psycopg2://", "postgresql://", 1)
    required = {
        "user": os.getenv("POSTGRES_USER"),
        "password": os.getenv("POSTGRES_PASSWORD"),
        "dbname": os.getenv("POSTGRES_DB"),
        "host": os.getenv("POSTGRES_HOST"),
        "port": os.getenv("POSTGRES_PORT", "5432"),
    }
    missing = [key for key, value in required.items() if not value]
    if missing:
        raise RuntimeError(f"Missing database configuration: {', '.join(missing)}")
    return required


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--without-demo", action="store_true", help="Load only system seed data.")
    args = parser.parse_args()
    if os.getenv("ALLOW_DATABASE_RESET") != "yes":
        raise RuntimeError(
            "Database reset refused. Set ALLOW_DATABASE_RESET=yes explicitly."
        )
    files = [RESET_FILE, *SCHEMA_FILES, *BASE_DATA_FILES]
    if not args.without_demo:
        files.extend(DEMO_DATA_FILES)
    statements = [(path, path.read_text(encoding="utf-8")) for path in files]
    connection_config = database_connection()
    connection = (
        psycopg2.connect(connection_config)
        if isinstance(connection_config, str)
        else psycopg2.connect(**connection_config)
    )
    with connection:
        with connection.cursor() as cursor:
            for path, statement in statements:
                try:
                    cursor.execute(statement)
                except psycopg2.Error as exc:
                    raise RuntimeError(f"SQL import failed in {path.relative_to(ROOT_DIR)}") from exc

    data_label = "system seed data" if args.without_demo else "system and demo seed data"
    print(f"Database rebuilt successfully from {len(files)} SQL files with {data_label}.")


if __name__ == "__main__":
    main()
