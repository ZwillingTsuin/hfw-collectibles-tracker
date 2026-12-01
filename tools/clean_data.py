"""
Prepare data/collectables.json for shipping. Run it after every new export of the list.

  python tools/clean_data.py [<exported collectables.json>]     default: clean data/collectables.json in place

The export comes from the author's own map tooling (not part of this repository). Only text is changed, never an
item's type, group, position or rule:
- "evidence" (the tooling's working notes, which the app does not use) becomes one short sentence per item;
- the reason on a type's unmatched entries is reworded;
- the quest hints the page shows ("how") are put in this project's own words.
A hint this script does not know stops it, so that nothing unchecked slips in.
"""
import json
import re
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "collectables.json"

EVIDENCE = {"site": "Placed at a fixed spot in the game data.",
            "quest": "Handed out by a quest or a script, so it has no map spot.",
            "unclear": "The place is not confirmed."}
UNMATCHED = "These are counted from the save, but which map spot they belong to is not known."

# hints with their own wording; the facts are the same
HINTS = {
    "Only inside Thebes during Faro's Tomb. Pick them up before you escape.":
        "Found inside Thebes while Faro's Tomb runs. Collect it before you escape.",
    "Only during Reach For The Stars (launch facility).":
        "Found at the launch facility while Reach For The Stars runs.",
}
# hints that follow a pattern: (pattern, new text)
PATTERNS = [
    (r"Wiki: only during (.+?)\.?$", r"Can only be picked up while \1 runs."),
    (r'Belongs to "(.+)"; start and play that quest\.$', r'Part of the quest "\1": start it and play it.'),
    (r'Complete the salvage contract "(.+)"\.$', r'Finish the salvage contract "\1".'),
    (r'Play "(.+)"; it is given during the quest\.$', r'Handed out while you play "\1".'),
    (r'Play "(.+)"; it is given with the objective "(.+)"\.$', r'Handed out in "\1" at the objective "\2".'),
]
# what the patterns above produce, so that a second run changes nothing
DONE = [r"Can only be picked up while .+ runs\.$", r'Part of the quest ".+": start it and play it\.$',
        r'Finish the salvage contract ".+"\.$', r'Handed out while you play ".+"\.$',
        r'Handed out in ".+" at the objective ".+"\.$']


def hint(text):
    if text in HINTS:
        return HINTS[text]
    if text in HINTS.values() or any(re.match(p, text) for p in DONE):
        return text
    for pattern, new in PATTERNS:
        if re.match(pattern, text):
            return re.sub(pattern, new, text)
    raise SystemExit(f"unknown quest hint, add own wording for it: {text!r}")


LEFT_OUT = {"totem"}  # types not shipped for now (War Totems: progress does not show correctly yet)


def clean(data):
    data["types"] = [t for t in data["types"] if t["id"] not in LEFT_OUT]
    data["items"] = [i for i in data["items"] if i["type"] not in LEFT_OUT]
    for t in data["types"]:
        if t.get("unmatched"):
            t["unmatched"]["why"] = UNMATCHED
    for item in data["items"]:
        item["evidence"] = [EVIDENCE.get(item["group"], EVIDENCE["unclear"])]
        quest = item.get("quest")
        if quest and quest.get("how"):
            quest["how"] = hint(quest["how"])
    return data


def dump(data):
    """One line per type and item: small, and a change shows up as a change of that line."""
    def lines(rows):
        return ",\n".join("  " + json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows)
    head = {k: v for k, v in data.items() if k not in ("types", "items")}
    return (json.dumps(head, ensure_ascii=False)[:-1] + ',\n"types": [\n' + lines(data["types"])
            + '\n],\n"items": [\n' + lines(data["items"]) + "\n]}\n")


def main():
    if len(sys.argv) > 2:
        sys.exit(__doc__)
    source = Path(sys.argv[1]) if len(sys.argv) == 2 else OUT
    data = clean(json.loads(source.read_text(encoding="utf-8-sig")))
    text = dump(data)
    if "gamehub" in text.lower():     # the private working tool's name must not ship
        sys.exit("the shipped list still names GameHub: add own wording in clean()")
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"{len(data['items'])} items -> data/collectables.json")


if __name__ == "__main__":
    main()
