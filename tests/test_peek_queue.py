import unittest

from lostpile.core.peek_queue import PeekEvent, PeekQueue


class PeekQueueTest(unittest.TestCase):
    def test_priority_dedup_and_fifo_order(self):
        q = PeekQueue(max_size=3)
        q.push(PeekEvent(key="notify", icon="a", title="Low", priority=50))
        q.push(PeekEvent(key="volume", icon="b", title="Vol 40%", priority=85))
        q.push(PeekEvent(key="volume", icon="b", title="Vol 60%", priority=85))
        q.push(PeekEvent(key="power", icon="c", title="Plugged", priority=75))

        self.assertEqual(len(q), 3)
        self.assertEqual(q.pop_next().title, "Vol 60%")
        self.assertEqual(q.pop_next().title, "Plugged")
        self.assertEqual(q.pop_next().title, "Low")
        self.assertIsNone(q.pop_next())

    def test_evicts_lowest_priority_when_full(self):
        q = PeekQueue(max_size=2)
        q.push(PeekEvent(key="k1", icon="i", title="1", priority=10))
        q.push(PeekEvent(key="k2", icon="i", title="2", priority=50))
        q.push(PeekEvent(key="k3", icon="i", title="3", priority=40))

        titles = [q.pop_next().title, q.pop_next().title]
        self.assertEqual(titles, ["2", "3"])


if __name__ == "__main__":
    unittest.main()
