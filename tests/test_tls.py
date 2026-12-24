"""The Python of Decky looks for certificates in a folder that SteamOS does not have."""

import ssl
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from translate_game import tls

NOWHERE = SimpleNamespace(cafile=None, capath=None)
SOMEWHERE = SimpleNamespace(cafile="/cert.pem", capath=None)
HERE = Path(__file__)


class CertificatesTest(unittest.TestCase):
    def loaded(self, known: SimpleNamespace, *bundles: Path) -> list[Path]:
        with (
            patch.object(tls, "BUNDLES", bundles),
            patch.object(ssl, "get_default_verify_paths", return_value=known),
            patch.object(ssl.SSLContext, "load_verify_locations") as load,
        ):
            load.reset_mock()
            result = tls.context()
        self.assertEqual(result.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(result.check_hostname)
        return [call.args[0] for call in load.call_args_list if call.args]

    def test_the_first_bundle_of_the_system_is_used_when_python_finds_none(self) -> None:
        self.assertEqual(self.loaded(NOWHERE, Path("/missing.crt"), HERE, HERE), [HERE])

    def test_nothing_changes_where_python_already_has_its_certificates(self) -> None:
        self.assertEqual(self.loaded(SOMEWHERE, HERE), [])
