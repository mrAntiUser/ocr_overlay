
"""Dummy renderer."""
from common.interfaces import RenderModule

class DummyRenderer(RenderModule):
    def render(self, screenshot, layouts):
        return screenshot.image
