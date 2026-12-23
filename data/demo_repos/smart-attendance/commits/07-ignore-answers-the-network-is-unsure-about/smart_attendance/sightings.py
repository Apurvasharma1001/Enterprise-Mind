"""Decide when a participant was seen well enough to be signed in."""

PICTURES_IN_A_ROW = 5
# The network names a participant for every face. For a visitor its probability is often lower.
LOWEST_PROBABILITY = 0.9


class Sightings:
    """Counts in how many pictures in a row the network has recognized each participant."""

    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    def add_picture(self, answers: list[tuple[str, float]]) -> list[str]:
        """Add the answers for the next picture's faces, and give the names to sign in now."""
        names = {name for name, probability in answers if probability >= LOWEST_PROBABILITY}
        # Whoever is not in this picture starts from zero again.
        self.counts = {name: self.counts.get(name, 0) + 1 for name in names}
        return [name for name, count in self.counts.items() if count == PICTURES_IN_A_ROW]
