
"""Dummy output module."""
from core.logger import get_logger
from common.interfaces import OutputModule

class DummyOutput(OutputModule):
    def show(self, image):
        get_logger().info("output", "Image displayed (stub)")
