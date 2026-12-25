"""
Launch the Toptica DLC Pro Qt5 GUI.

Usage:
    python examples/launch_qt_gui.py
    python examples/launch_qt_gui.py --port COM3
"""
import sys
import os

# Make sure the package is importable when run from the project root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from toptica_dlcpro.qt_gui import main

if __name__ == '__main__':
    main()
