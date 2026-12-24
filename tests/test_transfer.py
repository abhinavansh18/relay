import os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from relay import BLOCK, digest
from relay.store import initialize, pair, revoke, database
from relay.__main__ import send, receive


class Transfer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "sample"
        env = patch.dict(os.environ, RELAY_DB=str(self.path) + ".db")
        env.start()
        self.addCleanup(env.stop)
        from relay.api import app

        initialize()
        self.token = pair("test", 1)
        self.client = TestClient(app, headers={"Authorization": "Bearer " + self.token})
        self.addCleanup(self.client.close)

    def test_resume(self):
        self.path.write_bytes(b"A" * BLOCK * 2 + b"B" * BLOCK + b"C")
        with self.assertRaises(InterruptedError):
            send(self.client, self.path, interrupt=1)
        initialize()
        result = send(self.client, self.path)
        self.assertEqual(result["blocks"], 2)
        self.assertEqual(send(self.client, self.path)["sent"], 0)
        out = self.path.with_suffix(".out")
        receive(self.client, result["id"], out)
        self.assertEqual(out.read_bytes(), self.path.read_bytes())
        with self.assertRaises(FileExistsError):
            receive(self.client, result["id"], out)

    def test_download_reuses_local_blocks(self):
        a, b = b"A" * BLOCK, b"B" * BLOCK
        self.path.write_bytes(a + b + a + b + a + b"tail")
        job = send(self.client, self.path)["id"]
        out = self.path.with_suffix(".out")
        part = out.with_name(out.name + "." + job + ".part")
        part.write_bytes(a + b"damaged")
        with patch.object(self.client, "request", wraps=self.client.request) as calls:
            receive(self.client, job, out)
        self.assertEqual(out.read_bytes(), self.path.read_bytes())
        gets = [c.args[1] for c in calls.call_args_list if c.args[1].startswith("/blocks/")]
        self.assertEqual(gets, ["/blocks/" + digest(b), "/blocks/" + digest(b"tail")])

    def test_access(self):
        self.assertEqual(self.client.put("/blocks/bad", content=b"x").status_code, 422)
        self.assertEqual(
            self.client.put("/blocks/bad", content=b"x" * (BLOCK + 1)).status_code, 413
        )
        revoke(digest(self.token.encode()))
        self.assertEqual(self.client.get("/status").status_code, 401)

    def test_empty(self):
        self.path.touch()
        self.assertEqual(send(self.client, self.path)["blocks"], 0)

    def test_damage(self):
        self.path.write_bytes(b"a")
        job = send(self.client, self.path)["id"]
        with database() as db:
            db.execute("UPDATE blocks SET data=x'00'")
        self.assertEqual(self.client.post("/jobs/" + job + "/verify").status_code, 409)

        self.assertEqual(send(self.client, self.path)["sent"], 1)

    def test_quota(self):
        with patch.dict(os.environ, RELAY_QUOTA="1"):
            self.assertEqual(
                self.client.put("/blocks/" + digest(b"a"), content=b"a").status_code,
                507,
            )
