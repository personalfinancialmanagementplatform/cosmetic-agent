#!/usr/bin/env python3
"""Outbox schema/status/requeue operations; never invokes Zep or a model."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'cosmetic-agent'))


def main():
    from dotenv import load_dotenv
    load_dotenv(ROOT/'cosmetic-agent/.env', override=True)
    from database.postgres.connection import postgres_connection, close_postgres_pool
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['status', 'apply-schema', 'requeue'])
    parser.add_argument('--job-id', type=int)
    args = parser.parse_args()
    try:
        with postgres_connection() as conn:
            conn.execute("SET LOCAL statement_timeout = '15s'")
            conn.execute("SET LOCAL lock_timeout = '3s'")
            if args.operation == 'apply-schema':
                conn.execute((ROOT/'cosmetic-agent/database/postgres/migrations/0003_chat_memory_outbox.sql').read_text())
            elif args.operation == 'requeue':
                if not args.job_id:
                    parser.error('requeue requires --job-id after investigating the failed job')
                row = conn.execute("""
                    UPDATE zep_sync_outbox SET status='pending', attempts=0, available_at=now(),
                        lease_token=NULL, lease_until=NULL, last_error_type=NULL
                    WHERE id=%s AND status='dead' RETURNING id
                """, (args.job_id,)).fetchone()
                if not row:
                    raise ValueError('job_not_dead_or_missing')
            counts = conn.execute('SELECT status, count(*) AS count FROM zep_sync_outbox GROUP BY status').fetchall()
            failures = conn.execute("""
                SELECT id, attempts, last_error_type FROM zep_sync_outbox
                WHERE status='dead' ORDER BY id LIMIT 20
            """).fetchall()
        print(json.dumps({'operation': args.operation, 'counts': [dict(r) for r in counts],
                          'dead_jobs': [dict(r) for r in failures], 'model_requests': 0}))
    finally:
        close_postgres_pool()


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(json.dumps({'status': 'failed', 'error_type': type(error).__name__}))
        raise SystemExit(1)
