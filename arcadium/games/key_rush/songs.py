"""Public-domain melodies, transcribed as note strings ("E4", "F#5:0.5" = half a beat, "|" = bar line)."""

from __future__ import annotations

_BASE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def parse(text: str) -> list[tuple[int, float]]:
    """Turn a note string into [(midi, beats), ...]."""
    out = []
    for tok in text.split():
        if tok == "|":
            continue
        name, _, beats = tok.partition(":")
        i = 1
        acc = 0
        if name[i] == "#":
            acc, i = 1, i + 1
        elif name[i] == "b":
            acc, i = -1, i + 1
        midi = 12 * (int(name[i:]) + 1) + _BASE[name[0]] + acc
        out.append((midi, float(beats) if beats else 1.0))
    return out


SONGS = [
    {
        "title": "Ode to Joy", "composer": "Beethoven", "bpm": 112, "bar": 4.0, "wave": "pluck",
        "notes": "E4 E4 F4 G4 | G4 F4 E4 D4 | C4 C4 D4 E4 | E4:1.5 D4:0.5 D4:2 | "
                 "E4 E4 F4 G4 | G4 F4 E4 D4 | C4 C4 D4 E4 | D4:1.5 C4:0.5 C4:2 | "
                 "D4 D4 E4 C4 | D4 E4:0.5 F4:0.5 E4 C4 | D4 E4:0.5 F4:0.5 E4 D4 | C4 D4 G3:2 | "
                 "E4 E4 F4 G4 | G4 F4 E4 D4 | C4 C4 D4 E4 | D4:1.5 C4:0.5 C4:2",
    },
    {
        "title": "Twinkle Twinkle", "composer": "Traditional", "bpm": 100, "bar": 4.0, "wave": "bell",
        "notes": "C4 C4 G4 G4 | A4 A4 G4:2 | F4 F4 E4 E4 | D4 D4 C4:2 | G4 G4 F4 F4 | E4 E4 D4:2 | "
                 "G4 G4 F4 F4 | E4 E4 D4:2 | C4 C4 G4 G4 | A4 A4 G4:2 | F4 F4 E4 E4 | D4 D4 C4:2",
    },
    {
        "title": "Greensleeves", "composer": "Traditional", "bpm": 110, "bar": 3.0, "pickup": 1.0, "wave": "pluck",
        "notes": "A4 | C5:2 D5 | E5:1.5 F5:0.5 E5 | D5:2 B4 | G4:1.5 A4:0.5 B4 | C5:2 A4 | A4:1.5 G#4:0.5 A4 | "
                 "B4:2 G#4 | E4:2 A4 | C5:2 D5 | E5:1.5 F5:0.5 E5 | D5:2 B4 | G4:1.5 A4:0.5 B4 | "
                 "C5:1.5 B4:0.5 A4 | G#4:1.5 F#4:0.5 G#4 | A4:3",
    },
    {
        "title": "Canon in D", "composer": "Pachelbel", "bpm": 90, "bar": 4.0, "wave": "pluck",
        "notes": "F#5 E5 D5 C#5 | B4 A4 B4 C#5 | D5 C#5 B4 A4 | G4 F#4 G4 E4 | "
                 "D5:0.5 F#5:0.5 A5:0.5 F#5:0.5 C#5:0.5 E5:0.5 A5:0.5 E5:0.5 | "
                 "B4:0.5 D5:0.5 F#5:0.5 D5:0.5 A4:0.5 C#5:0.5 E5:0.5 C#5:0.5 | "
                 "G4:0.5 B4:0.5 D5:0.5 B4:0.5 D5:0.5 F#5:0.5 A5:0.5 F#5:0.5 | "
                 "G4:0.5 B4:0.5 D5:0.5 B4:0.5 A4:0.5 C#5:0.5 E5:0.5 A5:0.5",
    },
    {
        "title": "Fur Elise", "composer": "Beethoven", "bpm": 120, "bar": 3.0, "pickup": 1.0, "wave": "pluck",
        "notes": "E5:0.5 D#5:0.5 E5:0.5 D#5:0.5 E5:0.5 B4:0.5 D5:0.5 C5:0.5 | A4:1 C4:0.5 E4:0.5 A4:0.5 | "
                 "B4:1 E4:0.5 G#4:0.5 B4:0.5 | C5:1 E4:0.5 E5:0.5 D#5:0.5 | "
                 "E5:0.5 D#5:0.5 E5:0.5 B4:0.5 D5:0.5 C5:0.5 | A4:1 C4:0.5 E4:0.5 A4:0.5 | "
                 "B4:1 E4:0.5 C5:0.5 B4:0.5 | A4:2",
    },
]

for _s in SONGS:
    _s["seq"] = parse(_s["notes"])
