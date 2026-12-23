"""Decide when a participant was seen well enough to be signed in."""

PICTURES_IN_A_ROW = 5


class Sightings:
    """Counts in how many pictures in a row the network has recognized each participant."""

    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    def add_picture(self, names: set[str]) -> list[str]:
        """Add the names recognized in the next picture, and give those to sign in now."""
        # Whoever is not in this picture starts from zero again.
        self.counts = {name: self.counts.get(name, 0) + 1 for name in names}
        return [name for name, count in self.counts.items() if count == PICTURES_IN_A_ROW]
