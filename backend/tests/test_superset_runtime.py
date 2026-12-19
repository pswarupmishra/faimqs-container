import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch, Mock

spec = importlib.util.spec_from_file_location('superset_runtime', Path(__file__).resolve().parents[2] / 'superset/runtime.py')
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


class SupersetRuntimeTests(unittest.TestCase):
    def test_only_complete_verified_configuration_has_generation(self):
        config = dict(metadata_uri='metadata', source_uri='reader', service_key='key', superset_secret='secret')
        baseline = runtime.generation(config)
        self.assertIsNotNone(baseline)
        for key in config:
            self.assertIsNone(runtime.generation({k:v for k,v in config.items() if k != key}))
            self.assertNotEqual(baseline, runtime.generation({**config, key:'changed'}))
        self.assertEqual(baseline, runtime.generation(dict(reversed(list(config.items())))))

    def test_initialize_migrates_then_initializes_then_reconciles_dataset(self):
        with patch.object(runtime.subprocess, 'run') as run:
            runtime.initialize({'CONFIG':'snapshot'})
        commands = [call.args[0] for call in run.call_args_list]
        self.assertEqual(commands[0], ['superset','db','upgrade'])
        self.assertEqual(commands[1], ['superset','init'])
        self.assertIn('sync_dataset(shared())', commands[2][-1])
        self.assertTrue(all(call.kwargs['check'] for call in run.call_args_list))

    def test_stop_terminates_old_workers_before_switch(self):
        child = Mock()
        child.poll.return_value = None
        runtime.stop(child)
        child.terminate.assert_called_once()
        child.wait.assert_called_once_with(timeout=20)

    def test_database_change_stops_old_workers_and_initializes_new_generation(self):
        import json
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'shared.json'
            config = dict(metadata_uri='first', source_uri='first-reader', service_key='key', superset_secret='secret')
            source.write_text(json.dumps(config))
            handlers = {}
            old = Mock(); old.poll.return_value = None
            new = Mock(); new.poll.return_value = None
            ticks = []
            def sleep(_):
                ticks.append(True)
                if len(ticks) == 1:
                    source.write_text(json.dumps({**config, 'metadata_uri':'second', 'source_uri':'second-reader'}))
                else:
                    handlers[runtime.signal.SIGTERM]()
            snapshots = []
            def initialize(env):
                snapshots.append(json.loads(Path(env['FAIMQS_REPORTING_SHARED_FILE']).read_text()))
                if len(snapshots) == 2:
                    old.terminate.assert_called_once()
            with patch.dict(os.environ, {'FAIMQS_REPORTING_SHARED_FILE':str(source)}), \
                 patch.object(runtime.signal, 'signal', side_effect=lambda sig,fn: handlers.update({sig:fn})), \
                 patch.object(runtime.time, 'sleep', side_effect=sleep), \
                 patch.object(runtime, 'initialize', side_effect=initialize), \
                 patch.object(runtime.subprocess, 'Popen', side_effect=[old,new]):
                runtime.main()
            self.assertEqual([item['metadata_uri'] for item in snapshots], ['first','second'])
            new.terminate.assert_called_once()
