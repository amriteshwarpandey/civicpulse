"""The faults the platform knows, with the numbers that drive merging and priority."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Category:
    label: str
    hazard: int  # 0-40, how dangerous one untreated fault is
    merge_radius_m: float  # two photos further apart than this show different faults
    prompts: tuple[str, ...]  # text the image model compares photos with


CATEGORIES: dict[str, Category] = {
    "manhole": Category(
        "Open manhole", 40, 20,
        ("a photo of an open manhole without its round metal cover", "a photo of a deep round manhole shaft",
         "a photo of a missing manhole cover"),
    ),
    "water_leak": Category(
        "Water leak", 26, 45,
        ("a photo of water leaking from a broken pipe onto a street", "a photo of a burst water main",
         "a photo of a flooded road"),
    ),
    "pothole": Category(
        "Damaged road", 22, 20,
        ("a photo of a pothole in a road", "a photo of a pothole with loose gravel in broken asphalt",
         "a photo of cracked and crumbling asphalt", "a photo of a shallow hole in a road surface"),
    ),
    "streetlight": Category(
        "Broken streetlight", 18, 25,
        ("a photo of a street light", "a photo of a broken street lamp", "a photo of a lamp post"),
    ),
    "garbage": Category(
        "Overflowing bin", 12, 35,
        ("a photo of an overflowing garbage bin", "a photo of a pile of trash on a street",
         "a photo of garbage bags on the ground"),
    ),
}  # fmt: skip

# Photos that are not a fault. They are sent to a person instead of a department.
OTHER_PROMPTS = (
    "a selfie of a person", "a photo of food", "a photo of a pet", "a screenshot of a phone",
    "a photo of a document", "a photo of a room indoors", "a photo of a landscape", "a photo of a car",
)  # fmt: skip
