import logging
from threading import Condition, Thread
from time import monotonic


COMMAND_TIMEOUT = 0.4
STOP = (0, 0)


class Drive:
    def __init__(self, apply_motion):
        self.apply_motion = apply_motion
        self.condition = Condition()
        self.motion = STOP
        self.deadline = None
        self.failed = False
        self.closed = False
        self.watchdog = Thread(target=self.watch, daemon=True)
        self.apply_motion(*STOP)
        self.watchdog.start()

    @property
    def ready(self):
        with self.condition:
            return not self.failed and not self.closed

    def command(self, throttle, steering):
        motion = (throttle, steering)
        with self.condition:
            if self.failed or self.closed:
                return False
            try:
                if motion != self.motion:
                    self.apply_motion(*motion)
                    self.motion = motion
            except Exception:
                logging.exception("Could not set chassis motion")
                self.failed = True
                self.deadline = monotonic()
                self.condition.notify()
                return False

            self.deadline = None if motion == STOP else monotonic() + COMMAND_TIMEOUT
            self.condition.notify()
            return True

    def watch(self):
        with self.condition:
            while not self.closed:
                if self.deadline is None:
                    self.condition.wait()
                    continue
                remaining = self.deadline - monotonic()
                if remaining > 0:
                    self.condition.wait(remaining)
                    continue
                try:
                    self.apply_motion(*STOP)
                    self.motion = STOP
                    self.deadline = None
                except Exception:
                    if not self.failed:
                        logging.exception("Could not stop chassis")
                    self.failed = True
                    self.deadline = monotonic() + COMMAND_TIMEOUT

    def close(self):
        with self.condition:
            if self.closed:
                return
            self.closed = True
            self.condition.notify()
        self.watchdog.join()
        if self.motion != STOP or self.failed:
            self.apply_motion(*STOP)


def masterpi_drive():
    from common import mecanum

    chassis = mecanum.MecanumChassis()

    def apply_motion(throttle, steering):
        if not throttle and not steering:
            chassis.set_velocity(0, 0, 0)
            return
        speed = 30 * abs(throttle)
        direction = 270 if throttle < 0 else 90
        # MasterPi treats positive yaw as clockwise rotation.
        yaw_rate = 0.3 * steering
        chassis.set_velocity(speed, direction, yaw_rate)

    return Drive(apply_motion)
