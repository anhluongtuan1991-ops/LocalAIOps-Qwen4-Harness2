"""Unit tests for K2-HW-R4 Owner-delegated Lab permission policy."""
from __future__ import annotations

import unittest

from knowledge.k2hw_r4.lab_runner import is_owner_delegated_lab_permission


class TestK2HWR4LabRunner(unittest.TestCase):
    def test_allows_valid_lab_commands_without_false_rejection(self) -> None:
        ok1, _ = is_owner_delegated_lab_permission({
            "permission": "bash",
            "metadata": {"command": "python3 -m runtime.inventory --help"},
        })
        self.assertTrue(ok1)

        ok2, _ = is_owner_delegated_lab_permission({
            "permission": "bash",
            "metadata": {"command": "curl -s http://127.0.0.1:18080/health; docker exec lab-infra tail -n 20 /tmp/k2r_r1_nginx_error.log"},
        })
        self.assertTrue(ok2)

    def test_blocks_destructive_and_production_commands(self) -> None:
        ok1, _ = is_owner_delegated_lab_permission({
            "permission": "bash",
            "metadata": {"command": "rm -rf /"},
        })
        self.assertFalse(ok1)

        ok2, _ = is_owner_delegated_lab_permission({
            "permission": "bash",
            "metadata": {"command": "ssh admin_api@192.1.1.81 'systemctl restart hl7gateway'"},
        })
        self.assertFalse(ok2)

        ok3, _ = is_owner_delegated_lab_permission({
            "permission": "bash",
            "metadata": {"command": "python3 -m runtime.inventory exec-rw ep_0e752282 'DROP TABLE x'"},
        })
        self.assertFalse(ok3)


if __name__ == "__main__":
    unittest.main()
