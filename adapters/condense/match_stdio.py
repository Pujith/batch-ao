"""Offline validation of the pure matcher; future Condense integration, no broker IO."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from core.events import utc_text
from core.matching import DirectedMatcher, MatchConfig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--references', type=Path, required=True)
    parser.add_argument('--config', type=Path, required=True)
    args = parser.parse_args()
    references = [json.loads(line) for line in args.references.read_text().splitlines() if line.strip()]
    matcher = DirectedMatcher(references, MatchConfig(**json.loads(args.config.read_text())))
    for line in sys.stdin:
        if line.strip():
            event = matcher.match(json.loads(line), utc_text(datetime.now(timezone.utc)))
            print(json.dumps(event, allow_nan=False))


if __name__ == '__main__':
    main()
