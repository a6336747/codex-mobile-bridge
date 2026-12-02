"""A rejected local peer must not disable the App endpoint for everyone else.

The endpoint the App holds open is served by one accepting thread. When a
rejected connection escaped as an exception that thread used to fall out of its
``while`` loop, leaving the App with a live pipe nobody served: every later
metadata request then failed and account initialisation reported that the
desktop task state could not be confirmed.
"""
import threading
import unittest
from unittest.mock import patch

from bridge.clients.codex import desktop_host


class FakeListener:
    """Yields scripted results, then drains and raises like a closed pipe."""

    def __init__(self, streams):
        self.streams = list(streams)
        self.accepted = 0
        self.drained = False

    def accept(self):
        if not self.streams:
            self.drained = True
            raise EOFError('no more connections')
        self.accepted += 1
        item = self.streams.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item


class ListenerSurvivalTests(unittest.TestCase):
    def run_loop(self, streams, reject=()):
        listener = FakeListener(streams)
        served = []

        def follower(stream, **_kwargs):
            if stream in reject:
                raise PermissionError('本机服务与当前网关进程不匹配')
            served.append(stream)

        with patch.object(desktop_host, '_accept_follower', side_effect=follower):
            desktop_host._accept_loop(listener, stopped=threading.Event(), generation='g',
                                      token='t', sessions=None, verify=lambda: None,
                                      followers=set(), followers_lock=threading.Lock())
        return listener, served

    def test_a_rejected_peer_does_not_stop_the_listener(self):
        # The peer check lives in the per-connection path, so a foreign peer
        # must only cost its own connection.
        listener, served = self.run_loop(['foreign', 'good'], reject={'foreign'})
        self.assertEqual(served, ['good'],
                         'the healthy connection that follows a rejection is still served')
        self.assertTrue(listener.drained, 'the loop kept accepting until the listener ran dry')

    def test_a_dead_listener_ends_the_loop_instead_of_spinning(self):
        listener, served = self.run_loop([OSError('pipe gone')])
        self.assertEqual(served, [])
        self.assertEqual(listener.accepted, 1,
                         'an accept failure must end the loop rather than retry forever')


if __name__ == '__main__':
    unittest.main()
