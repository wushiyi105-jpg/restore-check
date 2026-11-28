import os
import tempfile
from pathlib import Path

os.environ.setdefault("RESTORE_CHECK_DB", str(Path(tempfile.mkdtemp()) / "test.db"))
