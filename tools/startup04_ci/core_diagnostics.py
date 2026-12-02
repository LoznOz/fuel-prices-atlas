"""Bounded code-only Core diagnostics; never format log inputs or exceptions."""
from collections import deque
import logging
from pathlib import Path
import re
import traceback

class CoreDiagnostics(logging.Handler):
    def __init__(self):
        super().__init__(logging.WARNING)
        self.rows=deque(maxlen=32)

    def emit(self,record):
        try:
            error=record.exc_info
            name=Path(record.pathname).name
            if not re.fullmatch(r'[A-Za-z0-9_.-]{1,160}\.py',name):return
            frames=([{'file':Path(frame.filename).name,'line':frame.lineno}
                for frame in traceback.extract_tb(error[2])[-6:]
                if re.fullmatch(r'[A-Za-z0-9_.-]{1,160}\.py',Path(frame.filename).name)] if error and error[2] else [])
            row={'file':name,'line':record.lineno,
                'exception':type(error[1]).__name__ if error and error[1] is not None else 'unknown',
                'frames':frames}
            if error and isinstance(error[1],ModuleNotFoundError):
                missing=error[1].name
                if isinstance(missing,str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.]{0,159}',missing):
                    row['missing_module']=missing
            self.rows.append(row)
        except Exception:
            # Diagnostic failure must not affect Core or the integration.
            pass

    def snapshot(self):return list(self.rows)
