import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from drive import masterpi_drive


class MasterPiDriveTest(unittest.TestCase):
    def test_throttle_translates_and_steering_rotates(self):
        chassis = Mock()
        common = SimpleNamespace(mecanum=SimpleNamespace(MecanumChassis=lambda: chassis))
        with patch.dict(sys.modules, {"common": common}):
            drive = masterpi_drive()
        self.addCleanup(drive.close)
        chassis.set_velocity.assert_called_once_with(0, 0, 0)

        commands = {
            (1, 0): (30, 90, 0),
            (-1, 0): (30, 270, 0),
            (0, -1): (0, 90, -0.3),
            (0, 1): (0, 90, 0.3),
            (1, -1): (30, 90, -0.3),
            (1, 1): (30, 90, 0.3),
            (-1, -1): (30, 270, -0.3),
            (-1, 1): (30, 270, 0.3),
            (0, 0): (0, 0, 0),
        }
        for command, expected in commands.items():
            with self.subTest(command=command):
                chassis.set_velocity.reset_mock()
                self.assertTrue(drive.command(*command))
                chassis.set_velocity.assert_called_once_with(*expected)
