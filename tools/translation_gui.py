#!/usr/bin/env python3
"""Launch the local editor with game-file import and automatic previews."""
import argparse
from pathlib import Path
import webbrowser

from editor_server import EditorServer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--import', dest='source', type=Path, help='CUE/BIN, ISO, ZIP, or extracted game folder')
    parser.add_argument('--cache', type=Path, default=Path(__file__).resolve().parents[1] / 'build/media-cache')
    parser.add_argument('--project', type=Path, help='open a saved project on startup')
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    with EditorServer(args.cache, args.port, args.source, args.project) as server:
        print(f'roo.lang editor: {server.url}', flush=True)
        print('Files remain local. Keep this process running; press Ctrl+C to stop.', flush=True)
        if not args.no_browser:
            webbrowser.open(server.url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
