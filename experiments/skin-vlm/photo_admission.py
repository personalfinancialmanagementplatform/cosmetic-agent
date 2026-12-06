"""File-based photo admission protocol; no network or model imports.

The shared lock spans the whole accepted request. Maintenance never expires
implicitly: invalid state fails closed. The controller owns the exclusive lock.
"""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path

PROTOCOL = 2

class PhotoAdmission:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.state = self.directory / 'photo-model.maintenance.json'
        self.lock = self.directory / 'photo-model.admission.lock'

    def blocked(self):
        try:
            value = json.loads(self.state.read_text())
            return not (value.get('schema') == 1 and value.get('blocked') is False)
        except FileNotFoundError:
            return False
        except (OSError, ValueError, AttributeError):
            return True

    @contextmanager
    def lease(self):
        descriptor = None
        acquired = False
        try:
            # Startup creates the parent; a missing/unreadable directory rejects
            # admission instead of accidentally running without the shared gate.
            descriptor = os.open(self.lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
            try:
                fcntl.flock(descriptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
                acquired = True
            except BlockingIOError:
                pass
            admitted = acquired and not self.blocked()
        except OSError:
            admitted = False
        try:
            yield admitted
        finally:
            if descriptor is not None:
                if acquired:
                    fcntl.flock(descriptor, fcntl.LOCK_UN)
                os.close(descriptor)
