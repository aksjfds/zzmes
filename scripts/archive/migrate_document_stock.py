"""Upgrade an existing development database in one transaction. Dry-run unless --apply."""

import argparse
import os
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from core.database import SessionLocal
from modules.planning.execution.persistence import Inspection
from modules.planning.materials.persistence import MaterialMove
from modules.planning.handoffs.stock import restore_legacy_document, document_shares
from core.schema_readiness import schema_ready
from core.schema_registry import registered_schema

ROOT = Path(__file__).resolve().parents[2]
UPGRADE = ROOT / "database/migrations/archive"


def archive(cursor):
    # Retain a private offline audit copy of the nonphysical lines retired by this upgrade.
    directory = ROOT / "outputs/document-stock-audit"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".jsonl")
    with open(path, "x", opener=lambda name, flags: os.open(name, flags, 0o600)) as output:
        for query in ("SELECT * FROM stock_reservation", "SELECT * FROM operation_ledger_line WHERE reservation_id IS NOT NULL"):
            cursor.execute(f"SELECT row_to_json(r)::text FROM ({query}) r ORDER BY r.id")
            for row in cursor:
                output.write(row[0] + "\n")
        output.flush()
        os.fsync(output.fileno())
    print("Archived", path)


def convert(cursor, apply):
    cursor.execute("SET LOCAL search_path TO public")
    cursor.execute("SET LOCAL lock_timeout = '5s'")
    cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended('zzmes:reverse-posting',0))")
    cursor.execute("SELECT to_regclass('public.stock_reservation'), to_regclass('public.stock_in_document')")
    old, has_documents = cursor.fetchone()
    if not old:
        return
    if not has_documents:
        cursor.execute((UPGRADE / "20270104_document_stock.sql").read_text())
    cursor.execute("""LOCK TABLE inspection, material_move, stock_reservation, operation_ledger_line,
        stock_source_balance, stock_in_warehouse, stock_in_operation, stock_in_document,
        stock_in_document_item IN ACCESS EXCLUSIVE MODE""")
    if apply:
        archive(cursor)
    # Before document balances existed, receipt loss was stored on the release
    # line. Move it to the matching physical debit, never infer ambiguous shares.
    cursor.execute("""
        CREATE TEMP TABLE legacy_losses ON COMMIT DROP AS
        SELECT l.reservation_id AS item, l.receipt_lost_quantity AS lost,
            (SELECT DISTINCT d.id FROM material_stock_consumption c
              JOIN operation_ledger_line d ON d.id=c.consumer_ledger_line_id
             WHERE c.source_ledger_line_id=r.source_ledger_line_id AND d.ledger_no=l.ledger_no
               AND c.output_ledger_line_id IS NULL AND c.quantity=l.receipt_lost_quantity) AS debit
        FROM operation_ledger_line l JOIN stock_reservation r ON r.id=l.reservation_id
        WHERE l.receipt_lost_quantity>0;
        ALTER TABLE legacy_losses ADD PRIMARY KEY (debit);
        ALTER TABLE operation_ledger_line DISABLE TRIGGER immutable_operation_ledger_line;
        DELETE FROM operation_ledger_line WHERE reservation_id IS NOT NULL;
        UPDATE stock_in_warehouse SET reserved_quantity=0 WHERE reserved_quantity<>0;
        UPDATE stock_in_operation SET reserved_quantity=0 WHERE reserved_quantity<>0;
        UPDATE stock_source_balance SET reserved_quantity=0 WHERE reserved_quantity<>0;
    """)
    cursor.execute((UPGRADE / "20270105_document_stock_at_creation.sql").read_text())
    cursor.execute("""
        UPDATE operation_ledger_line l SET receipt_item_id=x.item, receipt_lost_quantity=x.lost
        FROM legacy_losses x WHERE l.id=x.debit;
        SET CONSTRAINTS ALL IMMEDIATE;
        ALTER TABLE operation_ledger_line ENABLE TRIGGER immutable_operation_ledger_line;
        SET CONSTRAINTS ALL DEFERRED;
    """)


def migrate(session, *, apply=False):
    registered_schema()
    connection = session.connection()
    with connection.connection.cursor() as cursor:
        convert(cursor, apply)
        cursor.execute("SET LOCAL search_path TO mes_active, public")
    for model in (Inspection, MaterialMove):
        pending = select(model).where(model.received_at.is_(None), model.reversed_by.is_(None)).order_by(model.no)
        for document in session.scalars(pending):
            restore_legacy_document(session, document)
            shares = document_shares(session, document)
            print(document.no, sum(row.quantity for row in shares))
    connection.exec_driver_sql("SET CONSTRAINTS ALL IMMEDIATE")
    connection.exec_driver_sql("SET CONSTRAINTS ALL DEFERRED")
    if not schema_ready(connection):
        raise RuntimeError("Schema verification failed")
    if connection.exec_driver_sql("""
        SELECT id FROM stock s WHERE quantity <>
            (SELECT coalesce(sum(quantity),0) FROM stock_in_operation WHERE stock_id=s.id) +
            (SELECT coalesce(sum(quantity),0) FROM stock_in_warehouse WHERE stock_id=s.id) +
            (SELECT coalesce(sum(quantity),0) FROM stock_in_document WHERE stock_id=s.id)
        UNION ALL SELECT id FROM stock_in_document d WHERE quantity <>
            (SELECT coalesce(sum(remaining_quantity),0) FROM stock_source_balance WHERE stock_in_document_id=d.id)
    """).first():
        raise RuntimeError("Stock totals do not reconcile")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    with SessionLocal() as session:
        migrate(session, apply=args.apply)
        if args.apply:
            session.commit()
            print("Committed")
        else:
            session.rollback()
            print("Rolled back")
