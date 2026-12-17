"""Entry point: python -m c9_draft_room [--host 127.0.0.1] [--port 8000] [--demo]"""
from __future__ import annotations

import argparse
import os


def main() -> None:
    p = argparse.ArgumentParser(prog="c9_draft_room", description="Run the C9 Draft Room web app.")
    p.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    p.add_argument("--demo", action="store_true", help="force Demo Mode (synthetic data)")
    p.add_argument("--grid-data-dir", help="path to your clone of stl-hackathon-2026-grid-starter")
    args = p.parse_args()
    if args.demo:
        os.environ["C9DR_MODE"] = "demo"
    if args.grid_data_dir:
        os.environ["GRID_DATA_DIR"] = args.grid_data_dir
    import uvicorn
    from .server import create_app
    app = create_app()
    a = app.state.analytics
    print(f"C9 Draft Room | {a.overview()['mode_label']} | {len(a.games)} games | http://{args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
