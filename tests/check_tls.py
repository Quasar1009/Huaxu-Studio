"""Check the frozen HTTPS stack without an account, network or desktop window."""
import ssl
import subprocess
import sys
from pathlib import Path


def check(folder):
    # Some Python builds consult an extra PEM located next to ssl.py.
    extra = Path(ssl.__file__).with_name("codex-rejected-cas.pem")
    if extra.exists():
        installed = folder / "_internal" / extra.name
        assert installed.exists(), f"Missing TLS dependency: {installed.name}"
        assert installed.read_bytes() == extra.read_bytes()
    process = subprocess.run([str(folder.resolve() / "Huaxu.exe"), "--check-https"],
                             timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
    assert process.returncode == 0, f"HTTPS self-test failed: {process.returncode}"
    print("Frozen HTTPS client initialized successfully")


if __name__ == "__main__":
    check(Path(sys.argv[1] if len(sys.argv)>1 else "dist/Huaxu"))
