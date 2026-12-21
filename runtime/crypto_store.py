"""Fernet authenticated encryption for stored credentials (key stored on host, never in Git/DB)."""
from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path
from typing import Callable, Iterable

from cryptography.fernet import Fernet, InvalidToken

DEFAULT_KEY_FILE = Path(os.environ.get("AIOPS_KEY_FILE", "/data/aiops-qwen4/secrets/fernet.key"))


class KeyMissingError(RuntimeError):
    """Raised when encrypted credentials exist but the host key file is missing."""


def ensure_key(
    key_file: Path = DEFAULT_KEY_FILE,
    *,
    has_existing_secrets: bool = False,
    expected_key_ids: Iterable[str] | None = None,
    sample_ciphertext: str | None = None,
) -> tuple[bytes, str]:
    """Load existing Fernet key; fail closed on missing, invalid, or mismatched key identity."""
    expected_ids = {str(k).strip() for k in (expected_key_ids or ()) if str(k).strip()}
    if key_file.exists():
        try:
            raw = key_file.read_bytes().strip()
            fernet = Fernet(raw)  # validate format
        except Exception as exc:
            raise KeyMissingError(
                f"Fernet key file {key_file} is unreadable or invalid; refusing to overwrite."
            ) from exc
        key_id = hashlib.sha256(raw).hexdigest()[:12]
        if expected_ids and key_id not in expected_ids:
            raise KeyMissingError(
                f"Fernet key identity mismatch ({key_id} not in {sorted(expected_ids)}); refusing to encrypt with wrong key."
            )
        if sample_ciphertext:
            try:
                fernet.decrypt(sample_ciphertext.encode("ascii"))
            except Exception as exc:
                raise KeyMissingError(
                    f"Fernet key {key_id} failed ciphertext identity verification against existing DB secret."
                ) from exc
        return raw, key_id
    if has_existing_secrets or expected_ids or sample_ciphertext:
        raise KeyMissingError(
            f"Fernet key file {key_file} is missing while encrypted credentials exist in DB; refusing to regenerate."
        )
    key_file.parent.mkdir(parents=True, exist_ok=True)
    raw = Fernet.generate_key()
    tmp_file = key_file.with_name(f".{key_file.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        fd = os.open(str(tmp_file), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, raw)
            os.fsync(fd)
        finally:
            os.close(fd)
        try:
            os.chmod(tmp_file, 0o600)
        except OSError:
            pass
        try:
            os.link(tmp_file, key_file)
        except FileExistsError:
            raw = key_file.read_bytes().strip()
            Fernet(raw)
    finally:
        if tmp_file.exists():
            try:
                tmp_file.unlink()
            except OSError:
                pass
    try:
        os.chmod(key_file, 0o600)
    except OSError:
        pass
    key_id = hashlib.sha256(raw).hexdigest()[:12]
    return raw, key_id


def encrypt_secret(
    plaintext: str,
    key_file: Path = DEFAULT_KEY_FILE,
    *,
    has_existing_secrets: bool = False,
    expected_key_ids: Iterable[str] | None = None,
    sample_ciphertext: str | None = None,
) -> tuple[str, str]:
    raw, key_id = ensure_key(
        key_file,
        has_existing_secrets=has_existing_secrets,
        expected_key_ids=expected_key_ids,
        sample_ciphertext=sample_ciphertext,
    )
    token = Fernet(raw).encrypt(plaintext.encode("utf-8")).decode("ascii")
    return token, key_id


def decrypt_secret(ciphertext: str, key_file: Path = DEFAULT_KEY_FILE) -> str:
    raw, _ = ensure_key(key_file, has_existing_secrets=True)
    token_bytes = ciphertext.encode("ascii")
    try:
        return Fernet(raw).decrypt(token_bytes).decode("utf-8")
    except InvalidToken as exc:
        # Recover if a previous rotation committed DB ciphertexts just before replacing key_file
        for suffix in (".new", ".bak"):
            cand = key_file.with_suffix(suffix)
            if cand.is_file():
                try:
                    return Fernet(cand.read_bytes().strip()).decrypt(token_bytes).decode("utf-8")
                except Exception:
                    pass
        raise RuntimeError(f"Failed to decrypt credential with key {key_file}: invalid token/key mismatch") from exc


def rotate_key(
    reencrypt_callback: Callable[[Callable[[str], str]], int],
    key_file: Path = DEFAULT_KEY_FILE,
    *,
    rollback_callback: Callable[[], None] | None = None,
) -> dict[str, str | int]:
    """Rotate Fernet key atomically and re-encrypt all stored credentials with rollback on key-swap failure."""
    old_raw, old_id = ensure_key(key_file, has_existing_secrets=True)
    old_fernet = Fernet(old_raw)
    new_raw = Fernet.generate_key()
    new_fernet = Fernet(new_raw)
    new_id = hashlib.sha256(new_raw).hexdigest()[:12]

    bak_file = key_file.with_suffix(".bak")
    bak_file.write_bytes(old_raw)
    new_tmp = key_file.with_suffix(".new")
    new_tmp.write_bytes(new_raw)
    for p in (bak_file, new_tmp):
        try:
            os.chmod(p, 0o600)
        except OSError:
            pass

    def _reencrypt(ct: str) -> str:
        pt = old_fernet.decrypt(ct.encode("ascii"))
        return new_fernet.encrypt(pt).decode("ascii")

    count = reencrypt_callback(_reencrypt)
    try:
        new_tmp.replace(key_file)
    except Exception:
        # Roll back DB ciphertexts & key_id if key file swap fails so DB and key_file stay consistent
        if rollback_callback is not None:
            rollback_callback()
        if new_tmp.is_file():
            try:
                new_tmp.unlink()
            except OSError:
                pass
        raise
    if bak_file.is_file():
        try:
            bak_file.unlink()
        except OSError:
            pass
    return {"old_key_id": old_id, "new_key_id": new_id, "rotated_count": count}
