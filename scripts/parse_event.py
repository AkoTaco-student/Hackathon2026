#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path as _BootstrapPath
sys.path.insert(0, str(_BootstrapPath(__file__).resolve().parents[1]))

import argparse
from pathlib import Path

from client.parser import parse_json_file, write_events


def main() -> None:
    parser = argparse.ArgumentParser(description="Parse and sanitise JSON/JSONL security alerts into Sentinel schema v1")
    parser.add_argument("input", type=Path)
    parser.add_argument("--organisation-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    events = parse_json_file(args.input, args.organisation_id)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_events(events, args.output)
    print(f"Parsed {len(events)} event(s) -> {args.output}")


if __name__ == "__main__":
    main()
