"""Exercise deployment preflight without installing Docker or touching real volumes."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

class DeploymentScriptTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        shutil.copy(Path(__file__).resolve().parents[2]/'deploy.sh',self.root/'deploy.sh')
        bindir=self.root/'bin';bindir.mkdir()
        fake=bindir/'docker'
        fake.write_text('''#!/bin/sh
case "$1" in
 info) printf '%s\\n' "${FAKE_ENGINE_OS:-linux}"; exit 0;;
 volume) exit 1;;
 compose)
  case "$2" in
   version) exit 0;;
   up) if [ "${3:-}" = --help ]; then echo --wait; fi; exit 0;;
  esac;;
esac
exit 1
''');fake.chmod(0o755)
        self.env={**os.environ,'PATH':str(bindir)+os.pathsep+os.environ['PATH']}
    def tearDown(self):self.temp.cleanup()
    def run_script(self):return subprocess.run(['sh','deploy.sh'],cwd=self.root,env=self.env,text=True,capture_output=True)
    def test_fresh_secret_is_private_and_survives_redeploy(self):
        self.assertEqual(self.run_script().returncode,0)
        config=self.root/'.env';value=config.read_text()
        self.assertRegex(value,r'^POSTGRES_PASSWORD=[0-9a-f]{48}\nSUPERSET_DB_PASSWORD=[0-9a-f]{48}\n$')
        self.assertEqual(config.stat().st_mode&0o777,0o600)
        self.assertEqual(self.run_script().returncode,0)
        self.assertEqual(config.read_text(),value)
    def test_wrong_container_mode_stops_before_creating_credentials(self):
        self.env['FAKE_ENGINE_OS']='windows'
        result=self.run_script()
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Linux Docker engine',result.stderr)
        self.assertFalse((self.root/'.env').exists())
