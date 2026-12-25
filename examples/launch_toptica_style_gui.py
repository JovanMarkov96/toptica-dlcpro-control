"""
Launch the Toptica-style DLC Pro signal display GUI.

Usage:
    python examples/launch_toptica_style_gui.py
    python examples/launch_toptica_style_gui.py --port COM3
    python examples/launch_toptica_style_gui.py --host 192.168.178.1
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from toptica_dlcpro.toptica_style_gui import main

if __name__ == '__main__':
    main()
