"""One OS byte/flock lock per private audit directory, before SQLite BEGIN."""

import os
import time
from pathlib import Path


class FileLock:
    def __init__(self, directory, timeout=5):
        self.directory = Path(directory)
        self.timeout = timeout
        self.file = None

    def acquire(self):
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.file = open(self.directory / ".audit.lock", "a+b")
        if os.fstat(self.file.fileno()).st_size == 0:
            self.file.write(b"\x00")
            self.file.flush()
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                self.file.seek(0)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(self.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError:
                if time.monotonic() >= deadline:
                    self.file.close()
                    self.file = None
                    raise TimeoutError("Audit lock unavailable") from None
                time.sleep(0.01)

    def release(self):
        if self.file is not None:
            try:
                self.file.seek(0)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(self.file.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(self.file.fileno(), fcntl.LOCK_UN)
            finally:
                self.file.close()
                self.file = None

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *args):
        self.release()
