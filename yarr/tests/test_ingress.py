#!/usr/bin/env python3
"""Integration tests for the built add-on image (requires Docker and OpenSSL)."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
import uuid


IMAGE = os.environ.get("YARR_TEST_IMAGE", "yarr-ingress-test:session")
PREFIX = "/api/hassio_ingress/test-token"


def docker(*args, check=True):
    return subprocess.run(
        ["docker", *args], check=check, text=True, capture_output=True
    )


class IngressTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.network = "yarr-ingress-test-" + uuid.uuid4().hex[:12]
        cls.client = cls.network + "-client"
        cls.app = cls.network + "-app"
        cls.temp = tempfile.TemporaryDirectory()
        cls.config = Path(cls.temp.name) / "addons/self/options/config"
        cls.config.parent.mkdir(parents=True)
        (Path(cls.temp.name) / "mock.conf").write_text(
            "user root; pid /run/mock.pid; events {} "
            "http { server { listen 8080; root /supervisor; } }"
        )
        try:
            subprocess.run(
                [
                    "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-keyout", cls.temp.name + "/key.pem",
                    "-out", cls.temp.name + "/cert.pem",
                    "-subj", "/CN=localhost", "-days", "1",
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            docker("network", "create", "--subnet", "172.30.32.0/23",
                   "--gateway", "172.30.32.1", cls.network)
            docker("run", "-d", "--name", cls.client, "--network", cls.network,
                   "--ip", "172.30.32.2", "-v", f"{cls.temp.name}:/supervisor:ro",
                   "--entrypoint", "nginx", IMAGE, "-c", "/supervisor/mock.conf",
                   "-g", "daemon off;")
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        docker("rm", "-f", cls.app, cls.client, check=False)
        docker("network", "rm", cls.network, check=False)
        cls.temp.cleanup()

    def tearDown(self):
        docker("rm", "-f", self.app, check=False)

    def start_app(self, **overrides):
        options = {
            "ingress_enabled": True, "database": "/data/yarr.db",
            "client_timeout": "30s", "ssl": False,
            "certfile": "cert.pem", "keyfile": "key.pem", **overrides,
        }
        self.config.write_text(json.dumps({"result": "ok", "data": options}))
        docker(
            "run", "-d", "--name", self.app, "--network", self.network,
            "--ip", "172.30.32.3", "-e", "YARR_ADDR=0.0.0.0:7070",
            "-e", "SUPERVISOR_API=http://172.30.32.2:8080",
            "-v", f"{self.temp.name}:/ssl:ro", IMAGE,
        )
        for _ in range(100):
            result = self.curl("http://172.30.32.3:8099/", check=False)
            if result.returncode == 0:
                return
            if docker("inspect", "-f", "{{.State.Running}}", self.app).stdout.strip() != "true":
                break
            time.sleep(0.1)
        logs = docker("logs", self.app, check=False)
        self.fail("Ingress failed to start:\n" + logs.stdout + logs.stderr)

    def curl(self, url, *args, check=True):
        return docker("exec", self.client, "curl", "-skS", *args, url, check=check)

    def ingress(self, path, *args):
        return self.curl("http://172.30.32.3:8099" + path,
                         "-H", "X-Forwarded-Prefix: " + PREFIX, *args).stdout

    def test_default_ingress_and_direct(self):
        self.start_app()
        self.assertIn("<title>yarr!</title>", self.ingress("/"))
        self.assertIn("<title>yarr!</title>", self.curl("http://172.30.32.3:7070/").stdout)
        manifest = json.loads(self.ingress("/manifest.json"))
        self.assertEqual(manifest["start_url"], PREFIX + "/")
        self.assertEqual(manifest["icons"][0]["src"], PREFIX + "/static/favicon.png")
        legacy = self.curl("http://172.30.32.3:8099/manifest.json",
                           "-H", "X-Ingress-Path: " + PREFIX).stdout
        self.assertEqual(json.loads(legacy)["start_url"], PREFIX + "/")
        self.assertIn("running", json.loads(self.ingress("/api/status?test=1")))
        blocked = docker("exec", self.app, "curl", "-s", "-o", "/dev/null", "-w",
                         "%{http_code}", "http://127.0.0.1:8099/").stdout
        self.assertEqual(blocked, "403")

    def test_base_path_ssl_and_authentication(self):
        self.start_app(base_path="/news", ssl=True, username="reader", password="secret")
        self.assertIn("<title>yarr!</title>", self.ingress("/"))
        self.assertIn("<title>yarr!</title>", self.curl("https://172.30.32.3:7070/news/").stdout)
        self.assertEqual(json.loads(self.ingress("/manifest.json"))["start_url"], PREFIX + "/")
        redirect = self.ingress("/fever", "-i")
        self.assertIn("Location: " + PREFIX + "/fever/", redirect)
        unauthenticated = self.ingress("/api/status", "-o", "/dev/null", "-w", "%{http_code}")
        self.assertEqual(unauthenticated, "401")
        response = self.ingress("/login", "-i", "-X", "POST",
                                "--data", "username=reader&password=secret")
        cookie = next(line for line in response.splitlines()
                      if line.lower().startswith("set-cookie:"))
        self.assertIn("Path=" + PREFIX + "/", cookie)
        token = cookie.split(":", 1)[1].strip().split(";", 1)[0]
        self.assertIn("running", json.loads(self.ingress("/api/status", "-H", "Cookie: " + token)))
        logout = self.ingress("/logout", "-i", "-X", "POST", "-H", "Cookie: " + token)
        self.assertIn("Path=" + PREFIX + "/", logout)

    def test_authentication_without_base_path(self):
        self.start_app(username="reader", password="secret")
        response = self.ingress("/login", "-i", "-X", "POST",
                                "--data", "username=reader&password=secret")
        cookie = next(line for line in response.splitlines()
                      if line.lower().startswith("set-cookie:"))
        token = cookie.split(":", 1)[1].strip().split(";", 1)[0]
        self.assertIn("running", json.loads(self.ingress("/api/status", "-H", "Cookie: " + token)))

    def test_base_path_with_spaces(self):
        self.start_app(base_path="/my feeds")
        self.assertIn("<title>yarr!</title>", self.ingress("/"))
        self.assertIn("<title>yarr!</title>", self.curl("http://172.30.32.3:7070/my%20feeds/").stdout)
        manifest = json.loads(self.ingress("/manifest.json"))
        self.assertEqual(manifest["icons"][0]["src"], PREFIX + "/static/favicon.png")

    def test_ingress_can_be_disabled(self):
        options = {
            "ingress_enabled": False, "database": "/data/yarr.db",
            "client_timeout": "30s", "ssl": False,
            "certfile": "cert.pem", "keyfile": "key.pem",
        }
        self.config.write_text(json.dumps({"result": "ok", "data": options}))
        docker("run", "-d", "--name", self.app, "--network", self.network,
               "--ip", "172.30.32.3", "-e", "YARR_ADDR=0.0.0.0:7070",
               "-e", "SUPERVISOR_API=http://172.30.32.2:8080", IMAGE)
        for _ in range(100):
            direct = self.curl("http://172.30.32.3:7070/", check=False)
            if direct.returncode == 0:
                break
            time.sleep(0.1)
        logs = docker("logs", self.app, check=False)
        self.assertIn("<title>yarr!</title>", direct.stdout, logs.stdout + logs.stderr)
        self.assertNotEqual(self.curl("http://172.30.32.3:8099/", check=False).returncode, 0)


if __name__ == "__main__":
    unittest.main()
