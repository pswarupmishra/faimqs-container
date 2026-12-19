"""Restart Superset against each atomically published active database generation."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time


def generation(config):
    if not all(config.get(key) for key in ('metadata_uri', 'source_uri', 'service_key', 'superset_secret')):
        return None
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()


def initialize(env):
    subprocess.run(['superset', 'db', 'upgrade'], env=env, check=True)
    subprocess.run(['superset', 'init'], env=env, check=True)
    subprocess.run([sys.executable, '-c',
        "from superset.app import create_app; from faiqm_security import shared,sync_dataset; "
        "app=create_app(); ctx=app.app_context(); ctx.push(); sync_dataset(shared())"], env=env, check=True)


def stop(child):
    if child is None or child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(timeout=20)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()


def main():
    source = Path(os.environ['FAIMQS_REPORTING_SHARED_FILE'])
    child = None
    active = None
    running = True

    def shutdown(*_):
        nonlocal running
        running = False
    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    with tempfile.TemporaryDirectory(prefix='faiqm-superset-') as directory:
        snapshot = Path(directory) / 'shared.json'
        try:
            while running:
                try:
                    config = json.loads(source.read_text())
                    selected = generation(config)
                except (OSError, ValueError):
                    selected = None
                if selected != active or (child is not None and child.poll() is not None):
                    stop(child)
                    child = None
                    active = None
                if selected and child is None:
                    # Pin migrations and workers to one complete configuration, even
                    # if the backend publishes another generation during migration.
                    snapshot.write_text(json.dumps(config))
                    snapshot.chmod(0o600)
                    env = {**os.environ, 'FAIMQS_REPORTING_SHARED_FILE': str(snapshot)}
                    try:
                        initialize(env)
                        # Never serve a generation superseded during initialization.
                        if not running or generation(json.loads(source.read_text())) != selected:
                            continue
                        child = subprocess.Popen(['gunicorn', '--bind', os.getenv('FAIMQS_SUPERSET_BIND', '0.0.0.0:8088'),
                            '--workers', os.getenv('FAIMQS_SUPERSET_WORKERS', '2'), '--threads', '4', '--timeout', '180',
                            'superset.app:create_app()'], env=env)
                        active = selected
                        print('Superset initialized against the active configured database.', flush=True)
                    except (subprocess.SubprocessError, OSError, ValueError):
                        print('Superset initialization failed; retrying. Check database permissions and service logs.', flush=True)
                time.sleep(2)
        finally:
            stop(child)


if __name__ == '__main__':
    main()
