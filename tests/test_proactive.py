import os, tempfile, unittest
from pathlib import Path
os.environ["ROHOST_HOME"] = tempfile.mkdtemp()
from rohost.notify import notify
from rohost.proactive import enable
from rohost.store import Store

class ProactiveTest(unittest.TestCase):
    def test_enable_idempotent_and_notify(self):
        store = Store(Path(tempfile.mkdtemp()) / "t.db")
        self.assertEqual(len(enable(store)), 3)
        self.assertEqual(len(enable(store)), 0)
        notify(store, "Rohost: test ok", "done")
        self.assertEqual(store.notification_list()[0]["title"],
                         "Rohost: test ok")

if __name__ == "__main__":
    unittest.main()
