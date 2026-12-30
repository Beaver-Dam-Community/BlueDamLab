"""Read alternate starting configurations declared by an exercise author."""

import re
from dataclasses import dataclass
from pathlib import Path

from lab_json import read_json


@dataclass(frozen=True)
class PracticeInput:
    filename: str
    label: str
    path: Path


def practice_inputs(folder):
    manifest = folder / "practice-inputs.json"
    if not manifest.exists():
        return []
    entries = read_json(manifest)
    if not isinstance(entries, dict) or not entries:
        raise ValueError("Map each sample JSON filename to its display label in practice-inputs.json.")
    samples = []
    for filename, label in entries.items():
        if not re.fullmatch(r"[a-zA-Z0-9_-]+\.json", filename) or not isinstance(label, str) or not label.strip():
            raise ValueError("Give each sample a local JSON filename and a descriptive label in practice-inputs.json.")
        path = (folder / filename).resolve()
        if path.parent != folder.resolve() or not path.is_file():
            raise ValueError(f"Cannot find the declared sample {filename!r} inside this exercise.")
        samples.append(PracticeInput(filename, label.strip(), path))
    return samples
