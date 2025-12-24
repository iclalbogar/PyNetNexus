"""game_client.py

Tic-Tac-Toe Game Client.

Features:
- Connects to the Game Server using TCP.
- Uses 'game_protocol' for messaging.
- Handles UI updates in the main thread and network listening in a background thread.
- Displays the game board and status updates.

Usage:
    python game_client.py
"""
import socket
import threading
import queue
import tkinter as tk
from tkinter import ttk, messagebox
from game_protocol import GameProtocol


class GameClientApp:
    def __init__(self, master):
        self.master = master
        master.title("Tic-Tac-Toe Client")
        master.geometry("360x520")

        self.sock = None
        self.protocol = None
        self.listener_thread = None
        self.listener_running = threading.Event()
        self.game_running = True
        self.msg_queue = queue.Queue()

        # UI Variables
        self.nickname = tk.StringVar(value="Player")
        self.server_ip = tk.StringVar(value="127.0.0.1")
        self.server_port = tk.IntVar(value=5002)

        self._build_connect_frame()
        self._build_game_frame()

        self.show_connect()

        # Start polling the message queue
        self.master.after(100, self._poll_messages)

    def _build_connect_frame(self):
        self.connect_frame = ttk.Frame(self.master)

        ttk.Label(self.connect_frame, text="Server IP:").grid(row=0, column=0, sticky="w", padx=8, pady=6)
        ttk.Entry(self.connect_frame, textvariable=self.server_ip).grid(row=0, column=1, padx=8, pady=6)

        ttk.Label(self.connect_frame, text="Port:").grid(row=1, column=0, sticky="w", padx=8, pady=6)
        ttk.Entry(self.connect_frame, textvariable=self.server_port).grid(row=1, column=1, padx=8, pady=6)

        ttk.Label(self.connect_frame, text="Nickname:").grid(row=2, column=0, sticky="w", padx=8, pady=6)
        ttk.Entry(self.connect_frame, textvariable=self.nickname).grid(row=2, column=1, padx=8, pady=6)

        self.connect_button = ttk.Button(self.connect_frame, text="Connect", command=self.connect_to_server)
        self.connect_button.grid(row=3, column=0, columnspan=2, pady=12)

    def _build_game_frame(self):
        self.game_frame = ttk.Frame(self.master)
        
        self.status_label = ttk.Label(self.game_frame, text="Status: Not Connected", font=(None, 12), foreground="blue")
        self.status_label.pack(pady=8)

        self.grid_frame = ttk.Frame(self.game_frame)
        self.grid_frame.pack()

        self.buttons = []
        for r in range(3):
            row = []
            for c in range(3):
                # Using lambda to capture the index
                b = ttk.Button(self.grid_frame, text=" ", command=lambda i=(r * 3 + c): self._on_cell_click(i), width=8)
                b.grid(row=r, column=c, ipadx=15, ipady=15, padx=4, pady=4)
                row.append(b)
            self.buttons.append(row)

        self.disconnect_button = ttk.Button(self.game_frame, text="Disconnect", command=self.disconnect)
        self.disconnect_button.pack(pady=10)

    def show_connect(self):
        self.game_frame.pack_forget()
        self.connect_frame.pack(padx=12, pady=12, fill="x")

    def show_game(self):
        self.connect_frame.pack_forget()
        self.game_frame.pack(padx=12, pady=12, fill="both", expand=True)

    def connect_to_server(self):
        ip = self.server_ip.get().strip()
        try:
            port = int(self.server_port.get())
        except ValueError:
            messagebox.showerror("Error", "Invalid port number.")
            return
        
        nick = self.nickname.get().strip() or "Player"

        try:
            sock = socket.create_connection((ip, port), timeout=5)
        except Exception as e:
            messagebox.showerror("Connection Error", f"Could not connect to server: {e}")
            return

        self.sock = sock
        # Remove timeout to wait indefinitely for game moves
        self.sock.settimeout(None)
        self.protocol = GameProtocol(self.sock)

        # Start the background listener thread
        self.listener_running.set()
        self.listener_thread = threading.Thread(target=self._listener_worker, daemon=True)
        self.listener_thread.start()

        # Send JOIN message
        try:
            self.protocol.send_message("JOIN", {"nick": nick})
        except Exception as e:
            messagebox.showerror("Protocol Error", f"Failed to send JOIN: {e}")
            self.disconnect()
            return

        self.show_game()
        self._set_status("Waiting for opponent...")

    def _listener_worker(self):
        """Background thread that continuously listens for messages from the server."""
        try:
            while self.listener_running.is_set():
                # This blocks until a message arrives
                msg = self.protocol.receive_message()
                if msg is None:
                    continue
                
                mtype = msg.get("type")
                data = msg.get("data")
                
                # Push the message to the main thread queue
                self.msg_queue.put((mtype, data))
                
                # If the game ended, stop listening to avoid errors when server closes socket
                if mtype == "RESULT":
                    self.game_running = False
                    break
        except Exception as e:
            # Report error only if the game was supposed to be running
            if self.game_running:
                self.msg_queue.put(("ERROR", {"error": str(e)}))
        finally:
            self.msg_queue.put(("DISCONNECTED", {}))

    def _poll_messages(self):
        """Main thread checks the queue for new messages."""
        try:
            while True:
                mtype, data = self.msg_queue.get_nowait()
                self._handle_message(mtype, data)
        except queue.Empty:
            pass
        
        # Schedule next check
        self.master.after(100, self._poll_messages)

    def _handle_message(self, mtype, data):
        """Process messages and update UI."""
        if mtype == "START":
            mark = data.get("mark")
            if mark:
                self._set_status(f"Game Started - You are: {mark}")
            else:
                self._set_status("Game Started")
            
            state = data.get("state", {})
            self._apply_state(state)

        elif mtype == "STATE":
            self._apply_state(data)

        elif mtype == "RESULT":
            res = data.get("result")
            if res == "WIN":
                messagebox.showinfo("Game Over", "You Won! 🎉")
            elif res == "LOSE":
                messagebox.showinfo("Game Over", "You Lost 😞")
            else:
                messagebox.showinfo("Game Over", "Draw ⏳")
            
            self.game_running = False
            self._set_status("Game Over")

        elif mtype == "ERROR":
            err = data.get("error") or data.get("message") or str(data)
            messagebox.showerror("Server Error", err)

        elif mtype == "DISCONNECTED":
            self._set_status("Disconnected from server")
            self.disconnect_ui_state()

        elif mtype == "OK":
            # Server accepted the connection
            self._set_status("Connected, waiting for game...")

        else:
            print(f"Unknown message type: {mtype}")

    def _apply_state(self, state):
        """Update the board UI based on server state."""
        if not state:
            return
        
        cells = state.get("cells") or state.get("board") or []
        turn = state.get("turn")

        # Update buttons
        for i in range(9):
            r = i // 3
            c = i % 3
            text = " "
            
            if i < len(cells) and cells[i] is not None:
                # Ensure we only display clean strings 'X' or 'O'
                val = cells[i]
                if isinstance(val, str):
                    text = val.strip() if val.strip() else " "
                else:
                    text = str(val).strip()
                    if text in ['[]', '{}', '']: 
                        text = " "
            
            try:
                self.buttons[r][c].config(text=text)
            except Exception as e:
                print(f"UI Update Error: {e}")

        if turn:
            self._set_status(f"Turn: {turn}")

    def _on_cell_click(self, index):
        """Send a move request to the server."""
        if not self.protocol:
            return
        try:
            self.protocol.send_message("MOVE", {"pos": index})
        except Exception as e:
            messagebox.showerror("Error", f"Failed to send move: {e}")

    def _set_status(self, text):
        self.status_label.config(text=f"Status: {text}")

    def disconnect_ui_state(self):
        """Reset UI to connect screen."""
        for r in range(3):
            for c in range(3):
                self.buttons[r][c].config(text=" ")
        self.show_connect()

    def disconnect(self):
        """Close connection and clean up."""
        self.listener_running.clear()
        try:
            if self.sock:
                try:
                    self.sock.shutdown(socket.SHUT_RDWR)
                except Exception:
                    pass
                self.sock.close()
        finally:
            self.sock = None
            self.protocol = None
            self._set_status("Disconnected")
            self.disconnect_ui_state()


def main():
    root = tk.Tk()
    app = GameClientApp(root)
    # Ensure clean exit on window close
    root.protocol("WM_DELETE_WINDOW", lambda: (app.disconnect(), root.destroy()))
    root.mainloop()


if __name__ == "__main__":
    main()