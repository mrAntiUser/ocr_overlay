
"""Dummy output module."""
from common.interfaces import OutputModule

class DummyOutput(OutputModule):
    def show(self, image):
        print("Image displayed (stub)")
