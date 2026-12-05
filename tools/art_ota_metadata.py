import hashlib
import zipfile
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding


CERTIFICATE_SHA256 = "a40da80a59d170caa950cf15c18c454d47a39b26989d8b640ecd745ba71bf5dc"


def canonical(build, size, digest):
    return f"AERA-ART-VENDOR-BOOT-RECOVERY-1\n{build}\n{size}\n{digest}\n".encode()


def sign(payload, build, signing_directory):
    with zipfile.ZipFile(signing_directory / "zipsigner-3.0.jar") as archive:
        certificate = x509.load_pem_x509_certificate(archive.read("keys/testkey.x509.pem"))
        key = serialization.load_der_private_key(archive.read("keys/testkey.pk8"), password=None)
    if certificate.fingerprint(hashes.SHA256()).hex() != CERTIFICATE_SHA256:
        raise ValueError("The existing AERA OTA signing certificate changed")
    public = lambda value: value.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    if public(certificate.public_key()) != public(key.public_key()):
        raise ValueError("The AERA OTA signing identity does not match")
    digest = hashlib.sha256(payload).hexdigest()
    signature = key.sign(canonical(build, len(payload), digest), padding.PKCS1v15(), hashes.SHA256())
    return {"schema": 1, "device": "art", "target_partition": "vendor_boot", "fragment_name": "recovery",
            "fragment_type": 2, "encoding": "lz4-cpio", "build_time": build, "size": len(payload),
            "sha256": digest, "signature": signature.hex()}
