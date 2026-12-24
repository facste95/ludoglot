"""HTTPS certificates for a Python that does not know where the system keeps them.

Decky Loader brings its own Python, built to read them from /usr/lib/ssl. SteamOS has no such
folder, so every connection would be refused.
"""

import ssl
from pathlib import Path

BUNDLES = (
    Path("/etc/ssl/certs/ca-certificates.crt"),  # SteamOS, Arch, Debian and Ubuntu.
    Path("/etc/ssl/cert.pem"),
    Path("/etc/pki/tls/certs/ca-bundle.crt"),  # Fedora, and the systems based on it.
)


def context() -> ssl.SSLContext:
    """The usual strict checks, with the certificates of the system."""
    result = ssl.create_default_context()
    known = ssl.get_default_verify_paths()
    if known.cafile is None and known.capath is None:
        for bundle in BUNDLES:
            if bundle.is_file():
                result.load_verify_locations(bundle)
                break
    return result
