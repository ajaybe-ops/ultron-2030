"""Concrete embodiments: the simulated gridworld and the Raspberry Pi rig.

Both satisfy the four-method `body.port.Body` contract. Neither leaks its
hardware into the core: the gridworld has no hardware, and the rig's optional
`picamera2` / `RPi.GPIO` imports are confined to `pi_rig/rig.py`.
"""

from body.embodiments.gridworld import GridWorld
from body.embodiments.pi_rig import PiRig

__all__ = ["GridWorld", "PiRig"]
