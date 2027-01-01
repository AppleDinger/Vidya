"""
Offline Unit & Configuration Verification Suite for Phase 07 Deployment Infra.

Validates DEPLOY-01 (guarded st.secrets bridge, backend credential propagation,
packages.txt, .streamlit/config.toml [server], .streamlit/secrets.toml.example,
and secret hygiene) without requiring live Gemini, Supabase, Qdrant, or Docker.
"""

import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

try:
    import tomllib
except ImportError:  # pragma: no cover
    import tomli as tomllib  # type: ignore

import yaml

# Ensure root directory is on PYTHONPATH
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import auth, config, ingestion, storage


class _RaisingSecrets:
    """Stub mimicking Streamlit secrets when secrets.toml is missing."""

    def __getitem__(self, key):
        raise RuntimeError(f"StreamlitSecretNotFoundError: missing {key}")


class TestStreamlitSecretsBridgeTracer(unittest.TestCase):
    """Wave 0 + DEPLOY-01 tracer tests for src/config.py st.secrets bridge."""

    def test_cli_and_mcp_imports_do_not_load_streamlit(self):
        """Importing src.config, src.mcp_server, or src.eval_benchmark must not load streamlit."""
        script = (
            "import sys; "
            "import src.config, src.mcp_server, src.eval_benchmark; "
            "assert 'streamlit' not in sys.modules, 'streamlit was imported!'; "
            "print('OK')"
        )
        proc = subprocess.run(
            [sys.executable, "-c", script],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=f"stderr={proc.stderr}\nstdout={proc.stdout}")
        self.assertIn("OK", proc.stdout)
        self.assertNotIn("missing ScriptRunContext", proc.stderr)

    def test_os_getenv_takes_precedence_over_st_secrets(self):
        """os.getenv(key) must beat mocked st.secrets[key] when both are populated."""
        fake_st = SimpleNamespace(
            runtime=SimpleNamespace(exists=lambda: True),
            secrets={"GEMINI_API_KEY": "from-st-secrets"},
        )
        with (
            patch.dict(sys.modules, {"streamlit": fake_st}),
            patch.dict(os.environ, {"GEMINI_API_KEY": "from-os-env"}, clear=False),
        ):
            self.assertEqual(config.get_config_value("GEMINI_API_KEY"), "from-os-env")

    def test_st_secrets_used_only_when_runtime_exists(self):
        """get_config_value reads st.secrets iff os.getenv is empty AND st.runtime.exists() is True."""
        active_st = SimpleNamespace(
            runtime=SimpleNamespace(exists=lambda: True),
            secrets={"QDRANT_URL": " https://cloud.qdrant.io "},
        )
        inactive_st = SimpleNamespace(
            runtime=SimpleNamespace(exists=lambda: False),
            secrets={"QDRANT_URL": "https://should-not-read.qdrant.io"},
        )
        with patch.dict(os.environ, {"QDRANT_URL": ""}, clear=False):
            with patch.dict(sys.modules, {"streamlit": active_st}):
                self.assertEqual(config.get_config_value("QDRANT_URL"), "https://cloud.qdrant.io")
            with patch.dict(sys.modules, {"streamlit": inactive_st}):
                self.assertEqual(config.get_config_value("QDRANT_URL", "fallback"), "fallback")

    def test_missing_secrets_toml_raises_no_exception(self):
        """Simulated StreamlitSecretNotFoundError returns empty/default cleanly."""
        broken_st = SimpleNamespace(
            runtime=SimpleNamespace(exists=lambda: True),
            secrets=_RaisingSecrets(),
        )
        with (
            patch.dict(sys.modules, {"streamlit": broken_st}),
            patch.dict(os.environ, {"SUPABASE_URL": ""}, clear=False),
        ):
            self.assertEqual(config._get_streamlit_secret("SUPABASE_URL"), "")
            self.assertEqual(config.get_config_value("SUPABASE_URL", "default-val"), "default-val")

    def test_config_gates_honor_mocked_st_secrets_and_reject_placeholders(self):
        """get_active_api_key and is_*_configured honor mocked st.secrets and reject your_*."""
        env_clear = {
            "GEMINI_API_KEY": "",
            "GOOGLE_API_KEY": "",
            "SUPABASE_URL": "",
            "SUPABASE_SERVICE_ROLE_KEY": "",
            "QDRANT_URL": "",
            "QDRANT_API_KEY": "",
            "JWT_SECRET_KEY": "",
        }
        valid_st = SimpleNamespace(
            runtime=SimpleNamespace(exists=lambda: True),
            secrets={
                "GEMINI_API_KEY": "test-gemini-secret-value",
                "SUPABASE_URL": "https://proj.supabase.co",
                "SUPABASE_SERVICE_ROLE_KEY": "sb-service-token",
                "QDRANT_URL": "https://cluster.qdrant.io",
                "QDRANT_API_KEY": "qdrant-token",
                "JWT_SECRET_KEY": "jwt-signing-secret",
            },
        )
        placeholder_st = SimpleNamespace(
            runtime=SimpleNamespace(exists=lambda: True),
            secrets={
                "GEMINI_API_KEY": "your_gemini_api_key_here",
                "SUPABASE_URL": "your_supabase_url_here",
                "SUPABASE_SERVICE_ROLE_KEY": "your_supabase_service_role_key_here",
                "QDRANT_URL": "your_qdrant_url_here",
                "QDRANT_API_KEY": "your_qdrant_api_key_here",
                "JWT_SECRET_KEY": "your_jwt_secret_key_here",
            },
        )
        with (
            patch.dict(os.environ, env_clear, clear=False),
            patch.object(config, "GEMINI_API_KEY", ""),
            patch.object(config, "SUPABASE_URL", ""),
            patch.object(config, "SUPABASE_SERVICE_ROLE_KEY", ""),
            patch.object(config, "QDRANT_URL", ""),
            patch.object(config, "QDRANT_API_KEY", ""),
            patch.object(config, "JWT_SECRET_KEY", ""),
        ):
            with patch.dict(sys.modules, {"streamlit": valid_st}):
                self.assertEqual(config.get_active_api_key(), "test-gemini-secret-value")
                self.assertTrue(config.is_api_key_configured())
                self.assertTrue(config.is_supabase_configured())
                self.assertTrue(config.is_qdrant_configured())
                self.assertTrue(config.is_jwt_configured())

            with patch.dict(sys.modules, {"streamlit": placeholder_st}):
                self.assertFalse(config.is_api_key_configured())
                self.assertFalse(config.is_supabase_configured())
                self.assertFalse(config.is_qdrant_configured())
                self.assertFalse(config.is_jwt_configured())


class TestBackendSecretsPropagation(unittest.TestCase):
    """DEPLOY-01: verify auth, storage, and ingestion honor st.secrets via get_config_value."""

    def test_auth_resolves_jwt_cookie_and_guest_email_from_st_secrets(self):
        fake_st = SimpleNamespace(
            runtime=SimpleNamespace(exists=lambda: True),
            secrets={
                "JWT_SECRET_KEY": "cloud-jwt-secret-key-at-least-32-bytes",
                "JWT_TTL_HOURS": 48,
                "AUTH_COOKIE_SECURE": "true",
                "DEMO_GUEST_EMAIL": "cloud-guest@vidya.demo",
            },
        )
        env_clear = {
            "JWT_SECRET_KEY": "",
            "JWT_TTL_HOURS": "",
            "AUTH_COOKIE_SECURE": "",
            "DEMO_GUEST_EMAIL": "",
        }
        with (
            patch.dict(os.environ, env_clear, clear=False),
            patch.dict(sys.modules, {"streamlit": fake_st}),
            patch.object(auth, "JWT_SECRET_KEY", ""),
            patch.object(auth, "AUTH_COOKIE_SECURE", False),
            patch.object(auth, "DEMO_GUEST_EMAIL", "guest@vidya.demo"),
        ):
            self.assertEqual(auth._resolve_jwt_secret(), "cloud-jwt-secret-key-at-least-32-bytes")
            token = auth.create_access_token("u1", "user@example.com")
            decoded = auth.decode_access_token(token)
            self.assertIsNotNone(decoded)
            self.assertEqual(decoded["user_id"], "u1")

            login_cookie = auth.build_session_cookie_header(token)
            logout_cookie = auth.build_logout_cookie_header()
            self.assertIn("Secure", login_cookie)
            self.assertIn("Secure", logout_cookie)
            self.assertIn("Max-Age=172800", login_cookie)

            repo = storage.InMemoryStorageRepository()
            guest_user = auth.login_guest_demo(repo)
            self.assertEqual(guest_user["email"], "cloud-guest@vidya.demo")

    def test_storage_resolves_supabase_credentials_and_bucket_from_st_secrets(self):
        fake_st = SimpleNamespace(
            runtime=SimpleNamespace(exists=lambda: True),
            secrets={
                "SUPABASE_URL": "https://cloud.supabase.co",
                "SUPABASE_SERVICE_ROLE_KEY": "cloud-service-role",
                "SUPABASE_STORAGE_BUCKET": "cloud-vidya-pdfs",
            },
        )
        env_clear = {
            "SUPABASE_URL": "",
            "SUPABASE_SERVICE_ROLE_KEY": "",
            "SUPABASE_STORAGE_BUCKET": "",
        }
        fake_supabase_mod = SimpleNamespace(
            create_client=lambda url, key: SimpleNamespace(url=url, key=key)
        )
        with (
            patch.dict(os.environ, env_clear, clear=False),
            patch.dict(sys.modules, {"streamlit": fake_st, "supabase": fake_supabase_mod}),
            patch.object(config, "SUPABASE_URL", ""),
            patch.object(config, "SUPABASE_SERVICE_ROLE_KEY", ""),
            patch.object(storage, "SUPABASE_URL", ""),
            patch.object(storage, "SUPABASE_SERVICE_ROLE_KEY", ""),
            patch.object(storage, "SUPABASE_STORAGE_BUCKET", "vidya-pdfs"),
        ):
            client = storage.get_supabase_client()
            self.assertIsNotNone(client)
            self.assertEqual(client.url, "https://cloud.supabase.co")
            self.assertEqual(client.key, "cloud-service-role")

            repo = storage.StorageRepository()
            self.assertEqual(repo.bucket, "cloud-vidya-pdfs")

    def test_ingestion_resolves_qdrant_credentials_from_st_secrets(self):
        fake_st = SimpleNamespace(
            runtime=SimpleNamespace(exists=lambda: True),
            secrets={
                "QDRANT_URL": "https://cloud.qdrant.io:6333",
                "QDRANT_API_KEY": "cloud-qdrant-key",
            },
        )
        env_clear = {
            "QDRANT_URL": "",
            "QDRANT_API_KEY": "",
        }
        with (
            patch.dict(os.environ, env_clear, clear=False),
            patch.dict(sys.modules, {"streamlit": fake_st}),
            patch.object(config, "QDRANT_URL", ""),
            patch.object(config, "QDRANT_API_KEY", ""),
            patch.object(ingestion, "QDRANT_URL", ""),
            patch.object(ingestion, "QDRANT_API_KEY", ""),
            patch.object(ingestion, "QdrantClient") as mock_qdrant_cls,
        ):
            mock_qdrant_cls.return_value = "mock-qdrant-client"
            client = ingestion.get_qdrant_client()
            self.assertEqual(client, "mock-qdrant-client")
            mock_qdrant_cls.assert_called_once_with(
                url="https://cloud.qdrant.io:6333",
                api_key="cloud-qdrant-key",
            )


class TestStreamlitCloudPackagingAndHygiene(unittest.TestCase):
    """DEPLOY-01: verify packages.txt, .streamlit/config.toml, secrets.toml.example, and .gitignore."""

    def test_packages_txt_declares_libgomp1(self):
        packages_path = PROJECT_ROOT / "packages.txt"
        self.assertTrue(packages_path.exists(), "packages.txt must exist at repo root")
        lines = [line.strip() for line in packages_path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.strip().startswith("#")]
        self.assertIn("libgomp1", lines)

    def test_streamlit_config_toml_server_hardening_and_theme(self):
        config_path = PROJECT_ROOT / ".streamlit" / "config.toml"
        data = tomllib.loads(config_path.read_text(encoding="utf-8"))
        theme = data.get("theme", {})
        self.assertEqual(theme.get("base"), "light")
        server = data.get("server", {})
        self.assertIs(server.get("headless"), True)
        self.assertIs(server.get("enableXsrfProtection"), True)
        self.assertEqual(server.get("maxUploadSize"), 20)
        self.assertNotEqual(server.get("enableCORS"), False)

    def test_secrets_toml_example_schema_and_secret_hygiene(self):
        template_path = PROJECT_ROOT / ".streamlit" / "secrets.toml.example"
        self.assertTrue(template_path.exists(), ".streamlit/secrets.toml.example must exist")
        raw_template = template_path.read_text(encoding="utf-8")
        data = tomllib.loads(raw_template)

        expected_keys = {
            "GEMINI_API_KEY",
            "GEMINI_MODEL_NAME",
            "GEMINI_EMBEDDING_MODEL",
            "SUPABASE_URL",
            "SUPABASE_SERVICE_ROLE_KEY",
            "SUPABASE_STORAGE_BUCKET",
            "QDRANT_URL",
            "QDRANT_API_KEY",
            "QDRANT_COLLECTION_NAME",
            "JWT_SECRET_KEY",
            "JWT_TTL_HOURS",
            "AUTH_COOKIE_SECURE",
            "DEMO_GUEST_EMAIL",
        }
        self.assertTrue(expected_keys.issubset(set(data.keys())))
        self.assertEqual(str(data.get("AUTH_COOKIE_SECURE")).lower(), "true")

        # Placeholder values must be rejected by config gates
        fake_st = SimpleNamespace(
            runtime=SimpleNamespace(exists=lambda: True),
            secrets=data,
        )
        env_clear = {
            "GEMINI_API_KEY": "",
            "GOOGLE_API_KEY": "",
            "SUPABASE_URL": "",
            "SUPABASE_SERVICE_ROLE_KEY": "",
            "QDRANT_URL": "",
            "QDRANT_API_KEY": "",
            "JWT_SECRET_KEY": "",
        }
        with (
            patch.dict(os.environ, env_clear, clear=False),
            patch.dict(sys.modules, {"streamlit": fake_st}),
            patch.object(config, "GEMINI_API_KEY", ""),
            patch.object(config, "SUPABASE_URL", ""),
            patch.object(config, "SUPABASE_SERVICE_ROLE_KEY", ""),
            patch.object(config, "QDRANT_URL", ""),
            patch.object(config, "QDRANT_API_KEY", ""),
            patch.object(config, "JWT_SECRET_KEY", ""),
        ):
            self.assertFalse(config.is_api_key_configured())
            self.assertFalse(config.is_supabase_configured())
            self.assertFalse(config.is_qdrant_configured())
            self.assertFalse(config.is_jwt_configured())

        # Zero real credential prefixes in committed templates
        env_example_path = PROJECT_ROOT / ".env.example"
        for label, content in (
            (".streamlit/secrets.toml.example", raw_template),
            (".env.example", env_example_path.read_text(encoding="utf-8")),
        ):
            for bad_prefix in ("AIza", "eyJ", "sb_secret_"):
                self.assertNotIn(bad_prefix, content, f"Real credential pattern {bad_prefix} in {label}")

    def test_gitignore_excludes_env_and_streamlit_secrets(self):
        gitignore_lines = {
            line.strip()
            for line in (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        }
        self.assertIn(".env", gitignore_lines)
        self.assertIn(".streamlit/secrets.toml", gitignore_lines)


class TestContainerAndComposeInfra(unittest.TestCase):
    """DEPLOY-02: verify hardened Dockerfile, .dockerignore, and docker-compose.yml."""

    def test_dockerfile_hardening_and_healthcheck(self):
        dockerfile_path = PROJECT_ROOT / "Dockerfile"
        self.assertTrue(dockerfile_path.exists(), "Dockerfile must exist at repo root")
        content = dockerfile_path.read_text(encoding="utf-8")

        self.assertIn("FROM python:3.13-slim", content)
        for pkg in ("build-essential", "curl", "ca-certificates", "libgomp1"):
            self.assertIn(pkg, content)
        self.assertIn("COPY --chown=vidya:vidya . .", content)
        self.assertIn("USER vidya", content)
        self.assertIn("ms-marco-MiniLM-L-12-v2", content)
        self.assertIn("EXPOSE 8501", content)
        self.assertIn("HEALTHCHECK", content)
        self.assertIn("/_stcore/health", content)
        self.assertIn("ENTRYPOINT", content)
        self.assertRegex(content, r"streamlit.*run.*app\.py")

        # USER vidya must precede FlashRank pre-cache so /tmp cache is owned by vidya
        user_idx = content.index("USER vidya")
        cache_idx = content.index("ms-marco-MiniLM-L-12-v2")
        self.assertLess(user_idx, cache_idx, "USER vidya must precede FlashRank pre-cache")

        # Zero secrets or secret ENV/ARG declarations in Dockerfile
        for forbidden in (
            "GEMINI_API_KEY",
            "GOOGLE_API_KEY",
            "SUPABASE_SERVICE_ROLE_KEY",
            "QDRANT_API_KEY",
            "JWT_SECRET_KEY",
            "AIza",
            "sb_secret_",
        ):
            self.assertNotIn(forbidden, content)

    def test_dockerignore_exclusions_and_preserved_assets(self):
        dockerignore_path = PROJECT_ROOT / ".dockerignore"
        self.assertTrue(dockerignore_path.exists(), ".dockerignore must exist at repo root")
        entries = {
            line.strip()
            for line in dockerignore_path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        }

        required_exclusions = {
            ".env",
            ".env.*",
            ".git/",
            "venv/",
            ".venv/",
            "__pycache__/",
            "data/chroma_db/",
            "data/eval_chroma_db/",
            "data/uploads/",
            "data/summaries/",
            ".streamlit/secrets.toml",
            ".planning/",
            ".agents/",
            "tests/",
            "*.pdf",
        }
        missing = required_exclusions - entries
        self.assertEqual(missing, set(), f"Missing .dockerignore rules: {missing}")

        for must_keep in ("assets", "assets/", "data", "data/", "data/eval_results", "data/eval_results/", "data/eval_datasets", "data/eval_datasets/"):
            self.assertNotIn(must_keep, entries, f".dockerignore must not exclude {must_keep}")

    def test_docker_compose_topology_and_local_qdrant_profile(self):
        compose_path = PROJECT_ROOT / "docker-compose.yml"
        self.assertTrue(compose_path.exists(), "docker-compose.yml must exist at repo root")
        data = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
        self.assertIsInstance(data, dict)
        self.assertNotIn("version", data, "Deprecated top-level version key should be omitted")

        services = data.get("services", {})
        self.assertIn("vidya", services)
        self.assertIn("qdrant", services)

        vidya_svc = services["vidya"]
        self.assertEqual(vidya_svc.get("build", {}).get("dockerfile"), "Dockerfile")
        self.assertIn("8501:8501", vidya_svc.get("ports", []))
        self.assertIn(".env", vidya_svc.get("env_file", []))
        self.assertNotIn("depends_on", vidya_svc)
        vidya_hc = " ".join(str(x) for x in vidya_svc.get("healthcheck", {}).get("test", []))
        self.assertIn("/_stcore/health", vidya_hc)

        qdrant_svc = services["qdrant"]
        self.assertEqual(qdrant_svc.get("image"), "qdrant/qdrant:v1.15.1")
        self.assertEqual(qdrant_svc.get("profiles"), ["local-qdrant"])
        self.assertIn("6333:6333", qdrant_svc.get("ports", []))
        self.assertIn("6334:6334", qdrant_svc.get("ports", []))
        self.assertIn("qdrant_storage:/qdrant/storage", qdrant_svc.get("volumes", []))
        self.assertIn("QDRANT__SERVICE__API_KEY", qdrant_svc.get("environment", {}))
        qdrant_hc = " ".join(str(x) for x in qdrant_svc.get("healthcheck", {}).get("test", []))
        self.assertIn("/dev/tcp/127.0.0.1/6333", qdrant_hc)
        self.assertIn("/readyz", qdrant_hc)

        self.assertIn("qdrant_storage", data.get("volumes", {}))


class TestPortfolioShowcaseDocs(unittest.TestCase):
    """PORT-01 / PORT-02: verify live app URL, demo GIF, and README link hygiene."""

    def test_readme_portfolio_showcase_links_and_live_url(self):
        from src import __version__ as pkg_version

        self.assertEqual(pkg_version, "1.0.0")
        readme_path = PROJECT_ROOT / "README.md"
        content = readme_path.read_text(encoding="utf-8")

        self.assertIn("https://vidyabyapd.streamlit.app/", content)
        self.assertIn("v1.0.0", content)
        self.assertIn("assets/demo.gif", content)
        self.assertTrue((PROJECT_ROOT / "assets" / "demo.gif").exists())

        app_source = (PROJECT_ROOT / "app.py").read_text(encoding="utf-8")
        self.assertIn("from src import __version__ as VIDYA_VERSION", app_source)
        self.assertNotIn("Vidya v0.6.0", app_source)
        self.assertNotIn(">v0.6.0<", app_source)

        headings: list[str] = []
        slugs: set[str] = set()
        emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
        for line in content.splitlines():
            match = re.match(r"^#{1,6}\s+(.+)$", line)
            if match:
                heading_text = match.group(1).strip()
                headings.append(heading_text)
                self.assertIsNone(
                    emoji_re.search(heading_text),
                    f"Decorative emoji found in README heading: {heading_text}",
                )
                slug = re.sub(r"[^\w\s-]", "", heading_text.lower()).replace(" ", "-")
                slugs.add(slug)

        self.assertGreater(len(headings), 0)

        for _, target in re.findall(r"\[([^\]]+)\]\(([^)]+)\)", content):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            if target.startswith("#"):
                self.assertIn(
                    target[1:],
                    slugs,
                    f"Broken README anchor link: {target}",
                )
                continue
            rel_path = target.split("#", 1)[0]
            if rel_path:
                self.assertTrue(
                    (PROJECT_ROOT / rel_path).exists(),
                    f"Missing README relative target: {rel_path}",
                )


if __name__ == "__main__":
    unittest.main()
