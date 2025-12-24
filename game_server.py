"""game_server.py

Tic-Tac-Toe Game Server.

It listens for TCP connections on port 5002.
When two clients connect, it pairs them into a new game running in a separate thread.
It uses 'game_protocol' for messaging.

Usage:
    python game_server.py
"""
import socket
import threading
import time
from typing import List, Dict, Tuple

from game_protocol import GameProtocol, ProtocolError


HOST = "0.0.0.0"
PORT = 5002


def check_winner(board: List[str]) -> Tuple[bool, str]:
    """
    Check if there is a winner.
    Returns (True, symbol) if 'X' or 'O' won, otherwise (False, '').
    """
    wins = [
        (0, 1, 2), (3, 4, 5), (6, 7, 8),  # rows
        (0, 3, 6), (1, 4, 7), (2, 5, 8),  # columns
        (0, 4, 8), (2, 4, 6),             # diagonals
    ]
    for a, b, c in wins:
        if board[a] != ' ' and board[a] == board[b] == board[c]:
            return True, board[a]
    return False, ''


class Game(threading.Thread):
    def __init__(self, p1_sock: socket.socket, p2_sock: socket.socket):
        super().__init__(daemon=True)
        self.p1_sock = p1_sock
        self.p2_sock = p2_sock
        self.p1 = GameProtocol(p1_sock)
        self.p2 = GameProtocol(p2_sock)
        
        # Player IDs and symbols
        self.p1_id = 'p1'
        self.p2_id = 'p2'
        self.players = {self.p1_id: self.p1, self.p2_id: self.p2}
        self.symbol = {self.p1_id: 'X', self.p2_id: 'O'}
        
        self.board = [' '] * 9
        self.current = self.p1_id  # Player 1 starts
        self.lock = threading.Lock()
        self.running = True

    def send_to_both(self, mtype: str, data: Dict):
        """Helper to send a message to both players."""
        for gp in (self.p1, self.p2):
            try:
                gp.send_message(mtype, data)
            except Exception as e:
                print(f"Error sending {mtype}: {e}")

    def run(self):
        try:
            # Send START message to Player 1
            start_data_p1 = {
                'mark': 'X',
                'state': {'cells': self.board.copy(), 'turn': 'X'}
            }
            self.p1.send_message('START', start_data_p1)
            
            # Send START message to Player 2
            start_data_p2 = {
                'mark': 'O',
                'state': {'cells': self.board.copy(), 'turn': 'X'}
            }
            self.p2.send_message('START', start_data_p2)

            # Send initial board state to both
            self.send_state()

            while self.running:
                current_proto = self.players[self.current]
                try:
                    # Wait for a message from the current player
                    # Removed timeout to prevent disconnection during long thinks
                    msg = current_proto.receive_message()
                except ConnectionError:
                    # If current player disconnects, notify the other one
                    other = self.p2 if self.current == self.p1_id else self.p1
                    try:
                        other.send_message('ERROR', {'error': 'Opponent disconnected'})
                    except Exception:
                        pass
                    break
                except ProtocolError as e:
                    try:
                        current_proto.send_message('ERROR', {'error': str(e)})
                    except Exception:
                        pass
                    continue
                except Exception as e:
                    print(f"Unexpected error: {e}")
                    break

                # Handle the message
                mtype = msg.get('type')
                data = msg.get('data', {})

                if mtype == 'MOVE':
                    pos = data.get('pos')
                    
                    # Validate position
                    if pos is None or not isinstance(pos, int) or pos < 0 or pos > 8:
                        try:
                            current_proto.send_message('ERROR', {'error': 'Invalid position'})
                        except Exception:
                            pass
                        continue
                    
                    with self.lock:
                        if self.board[pos] != ' ':
                            try:
                                current_proto.send_message('ERROR', {'error': 'Cell already occupied'})
                            except Exception:
                                pass
                            continue
                        
                        # Apply the move
                        self.board[pos] = self.symbol[self.current]

                    # Broadcast new state
                    self.send_state()

                    # Check for win
                    win, sym = check_winner(self.board)
                    if win:
                        winner_id = self.p1_id if self.symbol[self.p1_id] == sym else self.p2_id
                        loser_id = self.p2_id if winner_id == self.p1_id else self.p1_id
                        try:
                            self.players[winner_id].send_message('RESULT', {'result': 'WIN'})
                        except Exception:
                            pass
                        try:
                            self.players[loser_id].send_message('RESULT', {'result': 'LOSE'})
                        except Exception:
                            pass
                        self.running = False
                        break
                    
                    # Check for draw
                    if all(cell != ' ' for cell in self.board):
                        self.send_to_both('RESULT', {'result': 'DRAW'})
                        self.running = False
                        break
                    
                    # Switch turn
                    self.current = self.p2_id if self.current == self.p1_id else self.p1_id

                elif mtype == 'JOIN':
                    # Acknowledge join (game already started logic handled by pairing)
                    try:
                        current_proto.send_message('OK', {'message': 'Joined game'})
                    except Exception:
                        pass
                    continue

                else:
                    try:
                        current_proto.send_message('ERROR', {'error': f'Unknown message type: {mtype}'})
                    except Exception:
                        pass

        finally:
            # Cleanup connections
            try:
                self.p1.close()
            except Exception:
                pass
            try:
                self.p2.close()
            except Exception:
                pass
            print('Game finished')

    def send_state(self):
        """Send the current board state to both players."""
        state = {
            'cells': self.board.copy(),
            'turn': self.symbol[self.current]
        }
        self.send_to_both('STATE', state)


class Server:
    def __init__(self, host=HOST, port=PORT):
        self.host = host
        self.port = port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((self.host, self.port))
        self.sock.listen(5)
        self.waiting: List[socket.socket] = []
        self.stop_event = threading.Event()

    def serve_forever(self):
        print(f"Server listening on {self.host}:{self.port}")
        try:
            while not self.stop_event.is_set():
                try:
                    client, addr = self.sock.accept()
                    print(f"Client connected from {addr}")
                    
                    # Add to waiting list. If 2 players are ready, start a game.
                    self.waiting.append(client)
                    if len(self.waiting) >= 2:
                        p1 = self.waiting.pop(0)
                        p2 = self.waiting.pop(0)
                        print("Starting a new game with 2 players...")
                        game = Game(p1, p2)
                        game.start()
                except Exception as e:
                    if not self.stop_event.is_set():
                        print(f"Accept error: {e}")
                    time.sleep(0.5)
        finally:
            try:
                self.sock.close()
            except Exception:
                pass

    def shutdown(self):
        self.stop_event.set()
        try:
            self.sock.close()
        except Exception:
            pass


if __name__ == '__main__':
    server = Server()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('Shutting down...')
        server.shutdown()