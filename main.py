"""
CEN437 Network Project - Master Launcher

This script launches all components of the project:
1. Network Toolkit (Part A)
2. Game Server (Part B)
3. Game Client (Part B)

Usage:
    python main.py
"""
import tkinter as tk
from tkinter import ttk
import subprocess
import os
import sys

class ProjectLauncher:
    def __init__(self, root):
        self.root = root
        self.root.title("CEN437 Network Project - Launcher")
        self.root.geometry("600x500")
        self.root.resizable(False, False)
        
        # Configure style
        style = ttk.Style()
        style.theme_use('clam')
        
        # Get the directory where this script is located
        self.project_dir = os.path.dirname(os.path.abspath(__file__))
        
        self._build_ui()
    
    def _build_ui(self):
        """Build the user interface."""
        # Title frame
        title_frame = ttk.Frame(self.root)
        title_frame.pack(pady=30)
        
        title_label = ttk.Label(
            title_frame,
            text="CEN437 Network Project",
            font=("Helvetica", 18, "bold")
        )
        title_label.pack()
        
        subtitle_label = ttk.Label(
            title_frame,
            text="PyNetNexus Launcher",
            font=("Helvetica", 12, "italic")
        )
        subtitle_label.pack()
        
        # Buttons frame
        buttons_frame = ttk.Frame(self.root)
        buttons_frame.pack(pady=30, padx=20, fill="both", expand=True)
        
        # Button 1: Network Toolkit (Part A)
        btn1 = ttk.Button(
            buttons_frame,
            text="🌐 Network Toolkit (Part A)",
            command=self.launch_network_toolkit,
            width=50
        )
        btn1.pack(pady=15, fill="x")
        
        # Button 2: Game Server (Part B)
        btn2 = ttk.Button(
            buttons_frame,
            text="🎮 Game Server (Part B)",
            command=self.launch_game_server,
            width=50
        )
        btn2.pack(pady=15, fill="x")
        
        # Button 3: Game Client (Part B)
        btn3 = ttk.Button(
            buttons_frame,
            text="👾 Game Client (Part B)",
            command=self.launch_game_client,
            width=50
        )
        btn3.pack(pady=15, fill="x")
        
        # Footer frame
        footer_frame = ttk.Frame(self.root)
        footer_frame.pack(side="bottom", pady=20)
        
        footer_label = ttk.Label(
            footer_frame,
            text="Student ID: 2021555008",
            font=("Helvetica", 10, "italic"),
            foreground="gray"
        )
        footer_label.pack()
    
    def launch_network_toolkit(self):
        """Launch Network Toolkit (Part A)."""
        script_path = os.path.join(self.project_dir, "network_toolkit.py")
        try:
            # sys.executable finds the python path automatically
            subprocess.Popen([sys.executable, script_path])
        except Exception as e:
            print(f"Error launching Network Toolkit: {e}")
    
    def launch_game_server(self):
        """
        Launch Game Server (Part B) in a new console window.
        This allows seeing server logs separately.
        """
        script_path = os.path.join(self.project_dir, "game_server.py")
        try:
            # CREATE_NEW_CONSOLE is a Windows-specific flag to open a new terminal window
            creation_flags = 0
            if os.name == 'nt':  # Check if running on Windows
                creation_flags = subprocess.CREATE_NEW_CONSOLE
                
            subprocess.Popen(
                [sys.executable, script_path],
                creationflags=creation_flags
            )
        except Exception as e:
            print(f"Error launching Game Server: {e}")
    
    def launch_game_client(self):
        """Launch Game Client (Part B)."""
        script_path = os.path.join(self.project_dir, "game_client.py")
        try:
            subprocess.Popen([sys.executable, script_path])
        except Exception as e:
            print(f"Error launching Game Client: {e}")


def main():
    root = tk.Tk()
    app = ProjectLauncher(root)
    root.mainloop()


if __name__ == "__main__":
    main()