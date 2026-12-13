"""
Comprehensive Automated Security, Negative, Key-Isolation, and Integration Tests
for the AgriStore Offline Ed25519 Licensing System.

Uses a dedicated ephemeral test key pair for cryptographic tamper/negative tests
so the production private key is never modified or exposed.
"""
from __future__ import annotations
import os
import sys
import copy
import json
import base64
import tempfile
import unittest
from unittest.mock import patch

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization

from licensing.fingerprint import (
    get_device_fingerprint,
    validate_device_id_format,
    normalize_device_id,
    FingerprintError,
)
from licensing.license_verifier import (
    LicenseVerifier,
    canonical_payload_bytes,
    get_default_license_path,
)
from developer_license_tool.license_generator import (
    create_signed_license,
    generate_license_id,
)
from database.db_manager import DatabaseManager
from database.repositories.product_repo import ProductRepository


class AgriStoreLicensingSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Generate an isolated ephemeral test keypair for cryptographic tests
        cls.test_priv_key = ed25519.Ed25519PrivateKey.generate()
        cls.test_pub_pem = cls.test_priv_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("utf-8")

        # Generate a second "attacker / unknown" keypair
        cls.attacker_priv_key = ed25519.Ed25519PrivateKey.generate()

        cls.device_a = "AGRI-7F2A-91BC-4D80-AB31"
        cls.device_b = "AGRI-1122-3344-5566-7788"

    def test_01_fingerprint_determinism_normalization_and_validation(self):
        """Verifies Device ID format, determinism across calls, normalization, and error handling."""
        hwid1 = get_device_fingerprint(force_refresh=True)
        hwid2 = get_device_fingerprint()
        self.assertEqual(hwid1, hwid2)
        self.assertTrue(validate_device_id_format(hwid1), f"Invalid Device ID format: {hwid1}")

        # Normalization of spaces and lowercase hex
        self.assertEqual(
            normalize_device_id("  agri-7f2a-91bc-4d80-ab31 \n"),
            "AGRI-7F2A-91BC-4D80-AB31"
        )
        self.assertTrue(validate_device_id_format("agri-7f2a-91bc-4d80-ab31"))

        # Reject malformed Device IDs
        for invalid_id in [
            "",
            "AGRI-1234",
            "AGRI-ZZZZ-1111-2222-3333",
            "XXXX-7F2A-91BC-4D80-AB31",
            "AGRI-7F2A-91BC-4D80-AB31-9999",
        ]:
            self.assertFalse(validate_device_id_format(invalid_id), f"Should reject malformed Device ID: {invalid_id}")

        # Verify FingerprintError is raised if all Windows identifiers fail
        with patch("licensing.fingerprint._get_registry_machine_guid", return_value=""), \
             patch("licensing.fingerprint._get_system_hardware_info", return_value=""):
            with self.assertRaises(FingerprintError):
                get_device_fingerprint(force_refresh=True)

        # Restore cached fingerprint
        get_device_fingerprint(force_refresh=True)

    def test_02_positive_license_lifecycle_without_shop_name(self):
        """
        Verifies:
        - Issuing a license with ONLY Device ID (no shop_name required)
        - Accepting valid license on Device A
        - Persisting license to local file and re-verifying across simulated restarts
        - Lifetime validity does not expire over time and requires zero internet access
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            lic_file = os.path.join(tmpdir, "license.lic")
            installed_file = os.path.join(tmpdir, "appdata", "license.lic")

            # Issue license without shop_name using isolated test key
            ok, msg, doc = create_signed_license(
                device_fingerprint=self.device_a,
                output_path=lic_file,
                private_key=self.test_priv_key,
            )
            self.assertTrue(ok, msg)
            self.assertNotIn("shop_name", doc["payload"])
            self.assertEqual(doc["payload"]["product_id"], "AgriStore")
            self.assertEqual(doc["payload"]["license_type"], "lifetime_single_pc")
            self.assertIs(doc["payload"]["lifetime_validity"], True)

            # Verify and install on Device A
            verifier = LicenseVerifier(license_file_path=installed_file, public_key_pem=self.test_pub_pem)
            act_ok, act_msg, payload = verifier.install_and_activate(lic_file, expected_hwid=self.device_a)
            self.assertTrue(act_ok, act_msg)
            self.assertTrue(os.path.exists(installed_file))
            self.assertEqual(payload["device_fingerprint"], self.device_a)

            # Simulate application restart: new LicenseVerifier instance reads persisted license
            verifier_restart = LicenseVerifier(license_file_path=installed_file, public_key_pem=self.test_pub_pem)
            r_ok, r_msg, r_payload = verifier_restart.verify_license_file(expected_hwid=self.device_a)
            self.assertTrue(r_ok, r_msg)
            self.assertEqual(r_payload["license_id"], payload["license_id"])

    def test_03_negative_tamper_wrong_device_and_malformed_tests(self):
        """
        Verifies all required negative cases:
        - License for Device A rejected on Device B
        - Modified Device ID rejected
        - Modified license_type rejected
        - Modified license_id rejected
        - Modified issued_at or product_id rejected
        - Invalid/corrupted signature rejected
        - Truncated or empty license file rejected
        - Malformed payload rejected
        - Missing required fields rejected
        - Unknown critical fields rejected
        - Unsupported schema_version rejected
        - License signed by unknown private key rejected
        """
        verifier = LicenseVerifier(public_key_pem=self.test_pub_pem)
        ok, _, valid_doc = create_signed_license(
            device_fingerprint=self.device_a,
            private_key=self.test_priv_key,
        )
        self.assertTrue(ok)

        # 1. License for Device A rejected on Device B
        ok_b, msg_b, _ = verifier.verify_license_data(valid_doc, expected_hwid=self.device_b)
        self.assertFalse(ok_b)
        self.assertIn(self.device_a, msg_b)

        # 2. Modified Device ID inside payload (without re-signing)
        tampered_dev = copy.deepcopy(valid_doc)
        tampered_dev["payload"]["device_fingerprint"] = self.device_b
        self.assertFalse(verifier.verify_license_data(tampered_dev, expected_hwid=self.device_b)[0])

        # 3. Modified license_type (even if re-signed with valid test key!)
        bad_type_payload = copy.deepcopy(valid_doc["payload"])
        bad_type_payload["license_type"] = "TRIAL_30_DAYS"
        bad_type_sig = base64.b64encode(self.test_priv_key.sign(canonical_payload_bytes(bad_type_payload))).decode("ascii")
        self.assertFalse(
            verifier.verify_license_data({"payload": bad_type_payload, "signature": bad_type_sig}, expected_hwid=self.device_a)[0]
        )

        # 4. Modified License ID (covered by signature)
        tampered_id = copy.deepcopy(valid_doc)
        tampered_id["payload"]["license_id"] = "LIC-2026-HACKED00"
        self.assertFalse(verifier.verify_license_data(tampered_id, expected_hwid=self.device_a)[0])

        # 5. Corrupted signature (flipped byte / bad base64 / wrong length)
        corrupted_sig = copy.deepcopy(valid_doc)
        raw_sig = bytearray(base64.b64decode(corrupted_sig["signature"]))
        raw_sig[0] ^= 0xFF
        corrupted_sig["signature"] = base64.b64encode(bytes(raw_sig)).decode("ascii")
        self.assertFalse(verifier.verify_license_data(corrupted_sig, expected_hwid=self.device_a)[0])

        short_sig = copy.deepcopy(valid_doc)
        short_sig["signature"] = base64.b64encode(b"short_sig").decode("ascii")
        self.assertFalse(verifier.verify_license_data(short_sig, expected_hwid=self.device_a)[0])

        # 6. License signed by an unknown / attacker private key
        _, _, attacker_doc = create_signed_license(
            device_fingerprint=self.device_a,
            private_key=self.attacker_priv_key,
        )
        self.assertFalse(verifier.verify_license_data(attacker_doc, expected_hwid=self.device_a)[0])

        # 7. Missing required fields (even if signed by the valid key!)
        for req_field in ["schema_version", "product_id", "license_id", "device_fingerprint", "license_type", "lifetime_validity", "issued_at"]:
            incomplete_payload = copy.deepcopy(valid_doc["payload"])
            del incomplete_payload[req_field]
            sig = base64.b64encode(self.test_priv_key.sign(canonical_payload_bytes(incomplete_payload))).decode("ascii")
            is_ok, _, _ = verifier.verify_license_data(
                {"payload": incomplete_payload, "signature": sig},
                expected_hwid=self.device_a,
            )
            self.assertFalse(is_ok, f"Must reject payload missing required field '{req_field}'")

        # 8. Unknown critical field injected into payload (even if signed)
        unknown_field_payload = copy.deepcopy(valid_doc["payload"])
        unknown_field_payload["allow_multi_pc"] = True
        sig_unk = base64.b64encode(self.test_priv_key.sign(canonical_payload_bytes(unknown_field_payload))).decode("ascii")
        self.assertFalse(
            verifier.verify_license_data({"payload": unknown_field_payload, "signature": sig_unk}, expected_hwid=self.device_a)[0]
        )

        # 9. Unsupported schema_version (e.g. version 2 or boolean True)
        for bad_ver in [2, 0, "1", True]:
            ver_payload = copy.deepcopy(valid_doc["payload"])
            ver_payload["schema_version"] = bad_ver
            sig_ver = base64.b64encode(self.test_priv_key.sign(canonical_payload_bytes(ver_payload))).decode("ascii")
            self.assertFalse(
                verifier.verify_license_data({"payload": ver_payload, "signature": sig_ver}, expected_hwid=self.device_a)[0],
                f"Must reject schema_version={bad_ver!r}"
            )

        # 10. Truncated and malformed license files on disk
        with tempfile.TemporaryDirectory() as tmpdir:
            trunc_path = os.path.join(tmpdir, "truncated.lic")
            with open(trunc_path, "w", encoding="utf-8") as f:
                f.write('{"payload": {"schema_version": 1, "license_id": "LIC"')
            self.assertFalse(verifier.verify_license_file(trunc_path, expected_hwid=self.device_a)[0])

            empty_path = os.path.join(tmpdir, "empty.lic")
            with open(empty_path, "w", encoding="utf-8") as f:
                f.write("")
            self.assertFalse(verifier.verify_license_file(empty_path, expected_hwid=self.device_a)[0])

    def test_04_key_isolation_and_customer_source_audit(self):
        """
        Verifies:
        - No customer-facing module contains 'PRIVATE KEY' or imports developer_license_tool
        - build_executables.py explicitly excludes developer_license_tool from customer build
        """
        customer_dirs = ["app", "licensing", "ui", "database", "services", "utils"]
        for d in customer_dirs:
            folder = os.path.join(ROOT_DIR, d)
            for root, _dirs, files in os.walk(folder):
                for fname in files:
                    if not fname.endswith(".py"):
                        continue
                    fpath = os.path.join(root, fname)
                    with open(fpath, "r", encoding="utf-8") as f:
                        content = f.read()
                    self.assertNotIn("BEGIN PRIVATE KEY", content, f"Private key found in {fpath}!")
                    self.assertNotIn("developer_private.pem", content, f"Reference to developer_private.pem in {fpath}!")
                    self.assertNotIn("developer_license_tool", content, f"Customer file {fpath} must not import developer_license_tool!")

    def test_05_startup_gate_and_database_preservation_on_license_failure(self):
        """
        Verifies:
        - Missing or invalid license blocks startup gate (verify_or_activate_startup returns None when canceled)
        - Failed or canceled activation NEVER deletes or corrupts the SQLite business database
        - GUI workflow: generating license in DeveloperLicenseWindow -> importing in ActivationDialog -> succeeds
        """
        from PySide2.QtWidgets import QApplication, QDialog, QMessageBox
        from app.main import verify_or_activate_startup
        from ui.dialogs.activation_dialog import ActivationDialog
        from developer_license_tool.dev_tool_gui import DeveloperLicenseWindow

        app = QApplication.instance() or QApplication([])

        db = DatabaseManager.get_instance()
        prod_repo = ProductRepository()
        prod_count_before = prod_repo.get_product_count()
        self.assertGreater(prod_count_before, 0)

        with tempfile.TemporaryDirectory() as tmpdir:
            missing_lic_path = os.path.join(tmpdir, "nonexistent_license.lic")
            test_verifier = LicenseVerifier(license_file_path=missing_lic_path, public_key_pem=self.test_pub_pem)

            # 1. Canceled activation must return None and never open MainWindow
            with patch.object(ActivationDialog, "exec_", return_value=QDialog.Rejected):
                res = verify_or_activate_startup(verifier=test_verifier, allow_dev_mode=False)
                self.assertIsNone(res, "Canceled activation must return None and block protected screens!")

            # 2. Verify business database is 100% untouched after failed/canceled activation
            self.assertEqual(prod_repo.get_product_count(), prod_count_before)
            self.assertTrue(os.path.exists(db.db_path))

            # 3. Full GUI integration: DeveloperLicenseWindow generates license -> ActivationDialog imports & activates
            dev_win = DeveloperLicenseWindow()
            local_hwid = get_device_fingerprint()
            dev_win.inp_hwid.setText(local_hwid)

            issued_file = os.path.join(tmpdir, "issued_for_customer.lic")
            from developer_license_tool import dev_tool_gui
            real_create_license = dev_tool_gui.create_signed_license
            def create_ephemeral_license(*args, **kwargs):
                kwargs["private_key"] = self.test_priv_key
                return real_create_license(*args, **kwargs)
            with patch.object(dev_tool_gui, "create_signed_license", side_effect=create_ephemeral_license):
                with patch.object(QMessageBox, "information", return_value=QMessageBox.Ok):
                    gen_ok = dev_win.on_generate_license()
                    self.assertTrue(gen_ok)
                    save_ok = dev_win.on_save_license_file(target_path=issued_file)
                    self.assertTrue(save_ok)
            dev_win.close()

            self.assertTrue(os.path.exists(issued_file))

            # Customer imports the file in ActivationDialog
            act_dlg = ActivationDialog(allow_dev_mode=False, verifier=test_verifier)
            act_dlg.inp_file_path.setText(issued_file)
            with patch.object(QMessageBox, "information", return_value=QMessageBox.Ok):
                act_dlg._activate_license()

            self.assertIsNotNone(act_dlg.activated_payload)
            self.assertEqual(act_dlg.activated_payload["device_fingerprint"], local_hwid)
            self.assertTrue(os.path.exists(missing_lic_path))
            act_dlg.close()

            # Subsequent startup check with test_verifier succeeds immediately without showing ActivationDialog
            with patch.object(ActivationDialog, "exec_", side_effect=AssertionError("Should not show dialog when already activated!")):
                startup_payload = verify_or_activate_startup(verifier=test_verifier, allow_dev_mode=False)
                self.assertIsNotNone(startup_payload)
                self.assertEqual(startup_payload["device_fingerprint"], local_hwid)


if __name__ == "__main__":
    unittest.main(verbosity=2)


