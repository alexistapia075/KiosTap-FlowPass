"""V54 disaster recovery drill using synthetic transactions exclusively.

NEVER reads production business files or restores into a real service.
The purpose is to verify the ZIP, offsite mirror, WAL snapshot, records and
tracking secret can be restored into a disposable SQLite database.
"""
import os
import sqlite3
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backup_manager import create_backup, inspect_archive


def test_backup_recovery_and_tamper_detection(tmp_path, monkeypatch):
    monkeypatch.setenv('MESA_PRODUCTION', '0')
    monkeypatch.delenv('MESA_BACKUP_S3_BUCKET', raising=False)

    source = tmp_path / 'source'
    source.mkdir()
    db = source / 'test.sqlite3'
    key = source / 'tracking_secret.bin'
    media = source / 'uploads'
    media.mkdir()
    key.write_bytes(b'synthetic-test-key-no-production-secrets')
    (media / 'synthetic-logo.txt').write_text('logo fixture', encoding='utf-8')
    backups = tmp_path / 'backups'
    mirror = tmp_path / 'external-mirror'

    # Include WAL-mode commits and a realistic cash/order relationship.
    con = sqlite3.connect(db)
    try:
        con.execute('PRAGMA journal_mode=WAL')
        con.executescript("""
            CREATE TABLE businesses(id TEXT PRIMARY KEY, name TEXT NOT NULL);
            CREATE TABLE orders(id TEXT PRIMARY KEY, business_id TEXT NOT NULL,
                total_cents INTEGER NOT NULL, status TEXT NOT NULL);
            CREATE TABLE cash_events(id TEXT PRIMARY KEY, business_id TEXT NOT NULL,
                order_id TEXT NOT NULL, kind TEXT NOT NULL, amount_cents INTEGER NOT NULL);
        """)
        con.execute('INSERT INTO businesses VALUES (?, ?)', ('synthetic-business', 'Synthetic business'))
        con.execute('INSERT INTO orders VALUES (?, ?, ?, ?)',
                    ('synthetic-order', 'synthetic-business', 25900, 'paid'))
        con.execute('INSERT INTO cash_events VALUES (?, ?, ?, ?, ?)',
                    ('synthetic-cash', 'synthetic-business', 'synthetic-order', 'sale', 25900))
        con.commit()
        checksum_before = con.execute('SELECT sum(amount_cents) FROM cash_events').fetchone()[0]

        # A real backup must include committed WAL transactions.
        result = create_backup(db, key, media, backups, mirror_dir=mirror, retention=2)
        assert result['valid'] is True
        assert result['mirror'] == 'verificado'
        archive = backups / result['file']
        copied = mirror / result['file']
        assert archive.exists() and copied.exists()
        assert inspect_archive(archive)['sha256'] == inspect_archive(copied)['sha256']

        # Restore only to an empty, disposable directory.
        restored = tmp_path / 'dry-run-restore'
        restored.mkdir()
        with zipfile.ZipFile(archive) as z:
            (restored / 'restore.sqlite3').write_bytes(z.read('mesa_lista.sqlite3'))
            (restored / 'restored-secret.bin').write_bytes(z.read('tracking_secret.bin'))
            (restored / 'restored-logo.txt').write_bytes(z.read('uploads/synthetic-logo.txt'))

        restored_con = sqlite3.connect(restored / 'restore.sqlite3')
        try:
            assert restored_con.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
            assert restored_con.execute('SELECT count(*) FROM businesses').fetchone()[0] == 1
            assert restored_con.execute('SELECT count(*) FROM orders WHERE status=?', ('paid',)).fetchone()[0] == 1
            assert restored_con.execute('SELECT sum(amount_cents) FROM cash_events').fetchone()[0] == checksum_before
            assert restored_con.execute(
                'SELECT o.total_cents, c.amount_cents FROM orders o JOIN cash_events c ON o.id=c.order_id'
            ).fetchone() == (25900, 25900)
        finally:
            restored_con.close()
        assert (restored / 'restored-secret.bin').read_bytes() == key.read_bytes()
        assert (restored / 'restored-logo.txt').read_text(encoding='utf-8') == 'logo fixture'
        assert con.execute('SELECT count(*) FROM orders').fetchone()[0] == 1
    finally:
        con.close()

    # Changed content must be rejected even if the ZIP itself remains readable.
    tampered = tmp_path / 'tampered.zip'
    with zipfile.ZipFile(archive) as src, zipfile.ZipFile(tampered, 'w') as dst:
        for info in src.infolist():
            payload = src.read(info.filename)
            if info.filename == 'tracking_secret.bin':
                payload = b'not-the-original-synthetic-tracking-key'
            dst.writestr(info.filename, payload)
    with pytest.raises(ValueError, match='Suma de comprobación'):
        inspect_archive(tampered)


def test_backup_retention_after_verified_snapshot(tmp_path, monkeypatch):
    monkeypatch.setenv('MESA_PRODUCTION', '0')
    monkeypatch.delenv('MESA_BACKUP_S3_BUCKET', raising=False)
    db, key = tmp_path / 'sample.sqlite3', tmp_path / 'secret.bin'
    media, backups = tmp_path / 'media', tmp_path / 'backups'
    key.write_bytes(b'synthetic-key')
    media.mkdir()
    with sqlite3.connect(db) as con:
        con.execute('CREATE TABLE sales(id TEXT PRIMARY KEY, amount_cents INT)')
        con.execute('INSERT INTO sales VALUES (?, ?)', ('synthetic', 10000))
    for i in range(3):
        result = create_backup(db, key, media, backups, retention=2)
        assert result['valid'] is True
    kept = list(backups.glob('mesa_lista_*.zip'))
    assert len(kept) == 2
    assert all(inspect_archive(x)['valid'] for x in kept)
