"""Small JSON store with atomic writes."""
import json
import os
import tempfile
import threading


class Store:
    def __init__(self, directory):
        os.makedirs(directory, mode=0o700, exist_ok=True)
        self._directory = directory
        self._path = os.path.join(directory, "state.json")
        self._lock = threading.Lock()

    def read(self):
        try:
            with open(self._path, encoding="utf-8") as handle:
                return json.load(handle)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def update(self, values):
        with self._lock:
            state = {**self.read(), **values}
            # mkstemp creates the file with mode 600.
            descriptor, temporary = tempfile.mkstemp(dir=self._directory)
            try:
                with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                    json.dump(state, handle, ensure_ascii=False)
                os.replace(temporary, self._path)
            except BaseException:
                os.unlink(temporary)
                raise
