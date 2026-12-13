"""Durable, fail-closed recovery for a multi-file restore on one Linux filesystem.
The journal directory must reside on persistent local storage, not ephemeral /tmp.
"""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import uuid

JOURNAL_DIR = Path(os.environ.get('AYU_RESTORE_JOURNAL_DIR', '.ayu_restore_journal')).resolve()

def _sync_dir(path):
    fd = os.open(str(path), os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
    try: os.fsync(fd)
    finally: os.close(fd)

def _write_durable(path, data):
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.pending_', delete=False) as f:
        temp = Path(f.name)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(temp, path)
        _sync_dir(path.parent)
    finally:
        temp.unlink(missing_ok=True)

def _digest(data):
    return hashlib.sha256(data).hexdigest()

@contextlib.contextmanager
def _guard():
    JOURNAL_DIR.mkdir(parents=True, exist_ok=True)
    with open(JOURNAL_DIR / '.restore.lock', 'a+b') as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try: yield
        finally: fcntl.flock(f.fileno(), fcntl.LOCK_UN)

def _restore_pending_locked():
    journals = sorted(JOURNAL_DIR.glob('txn_*/journal.json'))
    for journal in journals:
        txn = journal.parent
        manifest = json.loads(journal.read_text())
        if manifest.get('version') != 1 or manifest.get('state') not in ('prepared', 'committed'):
            raise RuntimeError(f'Invalid restore journal: {journal}')
        if manifest['state'] == 'committed':
            shutil.rmtree(txn)
            _sync_dir(JOURNAL_DIR)
            continue
        # Verify every backup before touching any destination. Fail closed.
        for entry in manifest['files']:
            path = Path(entry['path'])
            if not path.is_absolute():
                raise RuntimeError('Journal path is not absolute')
            if entry['existed']:
                backup = txn / entry['backup']
                if not backup.is_file() or _digest(backup.read_bytes()) != entry['sha256']:
                    raise RuntimeError(f'Backup journal missing/corrupt: {backup}')
        for entry in reversed(manifest['files']):
            target = Path(entry['path'])
            if entry['existed']:
                _write_durable(target, (txn / entry['backup']).read_bytes())
            elif target.exists():
                target.unlink()
                _sync_dir(target.parent)
        shutil.rmtree(txn)
        _sync_dir(JOURNAL_DIR)

def recover_pending_restores():
    """Call before app reads or writes operational files at startup."""
    with _guard():
        _restore_pending_locked()

def restore_files_durable(file_contents, lock_file=None):
    """Crash-safe rollback for a single host; all writers must coordinate.

    Prepared journal is persisted before the first replacement. If the process
    dies, startup recovery restores all original bytes.
    """
    if not isinstance(file_contents, dict):
        raise ValueError('Restore payload must be a dictionary')
    files = {str(Path(p).resolve()): v for p, v in file_contents.items()}
    if len(files) != len(file_contents) or not all(isinstance(v, bytes) for v in files.values()):
        raise ValueError('Duplicate destination or invalid restore bytes')
    with _guard():
        _restore_pending_locked()
        txn = JOURNAL_DIR / ('txn_' + uuid.uuid4().hex)
        txn.mkdir()
        _sync_dir(JOURNAL_DIR)
        entries = []
        prepared = False
        try:
            for index, (path, data) in enumerate(sorted(files.items())):
                target = Path(path)
                old = target.read_bytes() if target.exists() else None
                entry = {'path': path, 'existed': old is not None}
                if old is not None:
                    entry.update(backup=f'old_{index}.bin', sha256=_digest(old))
                    _write_durable(txn / entry['backup'], old)
                entries.append(entry)
            manifest = {'version': 1, 'state': 'prepared', 'files': entries}
            _write_durable(txn / 'journal.json', json.dumps(manifest).encode())
            prepared = True
            for path, data in sorted(files.items()):
                _write_durable(path, data)
            manifest['state'] = 'committed'
            _write_durable(txn / 'journal.json', json.dumps(manifest).encode())
            shutil.rmtree(txn)
            _sync_dir(JOURNAL_DIR)
        except BaseException:
            if prepared:
                _restore_pending_locked()
            else:
                shutil.rmtree(txn, ignore_errors=True)
            raise
