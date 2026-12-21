import argparse
import base64
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def main() -> None:
    default_path = Path.home() / ".coreweb-propulse" / "vapid-private.pem"
    parser = argparse.ArgumentParser(description="Generate a VAPID key pair for web push.")
    parser.add_argument("--private-key-file", type=Path, default=default_path)
    args = parser.parse_args()
    if args.private_key_file.exists():
        parser.error(f"Refusing to overwrite existing private key: {args.private_key_file}")

    private_key = ec.generate_private_key(ec.SECP256R1())
    args.private_key_file.parent.mkdir(parents=True, exist_ok=True)
    args.private_key_file.write_bytes(
        private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    if hasattr(args.private_key_file, "chmod"):
        args.private_key_file.chmod(0o600)

    public_numbers = private_key.public_key().public_numbers()
    public_key = (
        b"\x04"
        + public_numbers.x.to_bytes(32, "big")
        + public_numbers.y.to_bytes(32, "big")
    )
    public_key_b64 = base64.urlsafe_b64encode(public_key).rstrip(b"=").decode("ascii")
    print(f"VAPID_PUBLIC_KEY={public_key_b64}")
    print(f"VAPID_PRIVATE_KEY={args.private_key_file.resolve()}")
    print("Store the private key path in backend environment configuration; never commit the key.")


if __name__ == "__main__":
    main()
