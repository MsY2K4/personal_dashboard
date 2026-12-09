"""One-time setup: creates .env, generates the random keys and asks for a password.
Safe to run again: it never overwrites a value that is already filled in."""
import base64
import getpass
import re
import secrets
import shutil
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

ROOT = Path(__file__).resolve().parent.parent
ENV, EXAMPLE = ROOT / ".env", ROOT / ".env.example"


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def vapid_pair() -> tuple[str, str]:
    key = ec.generate_private_key(ec.SECP256R1())
    private = key.private_numbers().private_value.to_bytes(32, "big")
    public = key.public_key().public_bytes(serialization.Encoding.X962,
                                           serialization.PublicFormat.UncompressedPoint)
    return b64(public), b64(private)


def main() -> None:
    if not ENV.exists():
        shutil.copy(EXAMPLE, ENV)
    lines = ENV.read_text(encoding="utf-8").splitlines()

    def value(name: str) -> str:
        for line in lines:
            if line.startswith(name + "="):
                return line.split("=", 1)[1].strip().strip("\"'")
        return ""

    def put(name: str, new: str) -> None:
        for i, line in enumerate(lines):
            if line.startswith(name + "="):
                lines[i] = f"{name}={new}"
                return
        lines.append(f"{name}={new}")

    generated = {"SECRET_KEY": secrets.token_urlsafe(48), "CRON_SECRET": secrets.token_urlsafe(24)}
    if not (value("VAPID_PUBLIC_KEY") and value("VAPID_PRIVATE_KEY")):
        generated["VAPID_PUBLIC_KEY"], generated["VAPID_PRIVATE_KEY"] = vapid_pair()
    for name, new in generated.items():
        if not value(name):
            put(name, new)

    if len(value("APP_PASSWORD")) < 8:
        while True:
            password = getpass.getpass("Choose a login password (8+ characters, hidden while typing): ")
            if len(password) >= 8 and re.fullmatch(r"\S+", password):
                break
            print("Too short, or it contains spaces. Try again.")
        put("APP_PASSWORD", password)

    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\nDone. Your .env is ready.\n"
          "Optional: open .env to add GEMINI_API_KEY (chat) and DATABASE_URL (cloud database).\n"
          "Then start the app with the Python inside .venv:\n"
          "  Windows:        .\\.venv\\Scripts\\python.exe run.py\n"
          "  Linux / macOS:  .venv/bin/python run.py")


if __name__ == "__main__":
    sys.exit(main())
