"""Signals uncertainty in content, separately from broken security checks."""


class UncertainContent(ValueError):
    """A field cannot safely be handled by the normal bounded matcher."""
