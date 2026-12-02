"""The gateway must answer App CLI requests instead of rejecting them.

Launching the App from the gateway records the gateway itself in
CODEX_CLI_PATH. Anything inheriting that value (computer-use, node_repl)
runs `gateway.exe app-server`; that used to die with an argparse error.
"""
import importlib
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def gateway():
    """Import desktop.py without letting its argv dispatch run for real."""
    sys.modules.pop('desktop', None)
    with patch.object(sys, 'argv', ['desktop.py']):
        return importlib.import_module('desktop')


class GatewayCliPassthroughTests(unittest.TestCase):
    def setUp(self):
        self.module = gateway()
        self.addCleanup(sys.modules.pop, 'desktop', None)

    def test_every_gateway_action_keeps_its_own_dispatch(self):
        for action in self.module.ACTIONS:
            self.assertIsNone(self.module.passthrough_cli([action]),
                              f'{action} must not be forwarded to the CLI')

    def test_private_entry_points_are_never_forwarded(self):
        for entry in self.module.PRIVATE:
            self.assertIsNone(self.module.passthrough_cli([entry]))

    def test_removed_actions_are_still_rejected_by_the_gateway(self):
        # `shared-relay` was removed; inheriting it into the App's CLI would
        # silently start a Codex session instead of reporting the mistake.
        for removed in ('shared-relay', 'relay', 'manage', 'unknown-action'):
            self.assertIsNone(self.module.passthrough_cli([removed, '--data-dir', 'x']))

    def test_only_known_cli_subcommands_are_forwarded(self):
        for command in self.module.CLI_COMMANDS:
            self.assertNotIn(command, self.module.ACTIONS)
            self.assertNotIn(command, self.module.PRIVATE)

    def test_empty_arguments_still_start_the_gateway_window(self):
        self.assertIsNone(self.module.passthrough_cli([]))

    def test_app_cli_request_reaches_the_recorded_native_runtime(self):
        with patch('bridge.platforms.windows.codex_launch.recorded_cli',
                   return_value=r'C:\native\codex.exe') as resolve, \
             patch('bridge.clients.codex.desktop_runtime._read',
                   return_value={'version': 1, 'cli': r'C:\native\codex.exe'}), \
             patch.object(self.module.subprocess, 'call', return_value=0) as call:
            self.assertEqual(self.module.passthrough_cli(['app-server']), 0)
            self.assertEqual(call.call_args.args[0], [r'C:\native\codex.exe', 'app-server'])
            resolve.assert_called_once()

    def test_arguments_are_forwarded_verbatim_and_keep_their_order(self):
        with patch('bridge.platforms.windows.codex_launch.recorded_cli',
                   return_value=r'C:\native\codex.exe'), \
             patch('bridge.clients.codex.desktop_runtime._read', return_value={'version': 1}), \
             patch.object(self.module.subprocess, 'call', return_value=17) as call:
            self.assertEqual(self.module.passthrough_cli(['app-server', '--stdio', '-c', 'a=b']), 17)
            self.assertEqual(call.call_args.args[0],
                             [r'C:\native\codex.exe', 'app-server', '--stdio', '-c', 'a=b'])

    def test_unresolvable_runtime_leaves_the_gateway_to_fail_loudly(self):
        with patch('bridge.platforms.windows.codex_launch.recorded_cli',
                   side_effect=ValueError('调用 App 的原生 Codex CLI 不可用')), \
             patch.object(self.module.subprocess, 'call') as call:
            self.assertIsNone(self.module.passthrough_cli(['app-server']))
            call.assert_not_called()


if __name__ == '__main__':
    unittest.main()
