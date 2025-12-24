"""game_protocol.py

Helper class for sending and receiving JSON messages using TCP.
Messages are separated by a new line character.

Usage:
    gp = GameProtocol(sock)
    gp.send_message('HELLO', {'player_name': 'alice'})
    msg = gp.receive_message()  # returns a dictionary with 'type' and 'data'
"""
import json
import socket
from typing import Any, Dict, Optional


class ProtocolError(Exception):
    pass


class GameProtocol:
    def __init__(self, sock: socket.socket, max_message_size: int = 64 * 1024):
        """
        Initialize the protocol with a connected socket.
        It keeps a buffer to store incoming data until a full message is received.
        """
        self.sock = sock
        self._recv_buf = bytearray()
        self.max_message_size = max_message_size

    def send_message(self, message_type: str, data: Optional[Dict[str, Any]] = None) -> None:
        """
        Convert a message to JSON and send it with a new line at the end.

        Args:
            message_type: A short string (e.g., 'HELLO', 'MOVE').
            data: A dictionary containing the message details.
        """
        if data is None:
            data = {}
        envelope = {"type": message_type, "data": data}
        
        # Convert to JSON text
        text = json.dumps(envelope, ensure_ascii=False)
        # Add new line character and encode to bytes
        payload = (text + "\n").encode("utf-8")
        
        # Send all data
        self.sock.sendall(payload)

    def receive_message(self) -> Dict[str, Any]:
        """
        Wait for a new message and return it as a dictionary.
        This method blocks (waits) until a full line is received.
        """
        while True:
            # Check if we already have a full line in the buffer
            nl_index = self._recv_buf.find(b"\n")
            if nl_index != -1:
                # We found a new line
                line = bytes(self._recv_buf[:nl_index])
                # Remove the read line from the buffer
                del self._recv_buf[:nl_index + 1]
                break

            # If no new line, read more data from the network
            chunk = self.sock.recv(4096)
            if not chunk:
                # Socket connection closed
                raise ConnectionError("Connection closed by the other side")
            
            self._recv_buf.extend(chunk)
            
            # Security check: stop if the message is too big
            if len(self._recv_buf) > self.max_message_size:
                raise ProtocolError("Message is too large")

        # Decode the bytes to string
        try:
            text = line.decode("utf-8")
        except Exception as e:
            raise ProtocolError(f"Invalid UTF-8 encoding: {e}")

        # Parse JSON
        try:
            msg = json.loads(text)
        except Exception as e:
            raise ProtocolError(f"Invalid JSON format: {e}")

        # Check if the message has the correct structure
        if not isinstance(msg, dict) or "type" not in msg or "data" not in msg:
            raise ProtocolError("Message must contain 'type' and 'data' fields")

        return msg

    def close(self) -> None:
        """Close the socket connection."""
        try:
            self.sock.close()
        except Exception:
            pass