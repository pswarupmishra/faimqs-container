"""Atomic, durable schema snapshot storage beside the database configuration."""
import json, os, tempfile, threading
from pathlib import Path
from .database_settings import settings_path
LOCK=threading.Lock()
def snapshot_path():
    return Path(os.getenv('FAIMQS_DATA_MODEL_FILE',str(settings_path().with_name('data-model.json'))))
def load():
    path=snapshot_path()
    return json.loads(path.read_text()) if path.exists() else None
def save(data):
    path=snapshot_path();path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix='.data-model-')
    try:
        with os.fdopen(fd,'w') as f:
            os.fchmod(f.fileno(),0o600);json.dump(data,f);f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)
