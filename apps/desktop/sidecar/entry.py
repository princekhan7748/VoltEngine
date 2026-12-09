"""Entry point for the PyInstaller-bundled VoltEngine solver sidecar."""

from __future__ import annotations

import multiprocessing

from voltengine.api.app import main


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
