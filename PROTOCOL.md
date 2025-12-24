# Custom Application-Layer Protocol for Tic-Tac-Toe (TCP)

This document describes a small JSON-over-TCP protocol used by the project's multiplayer Tic-Tac-Toe service. It is intended to be human readable and easy to implement.

Overview
- Messages are JSON objects encoded in UTF-8.
- Framing: messages are separated by a single newline character (`\n`). Every message sent MUST end with `\n`.
- Transport: TCP (stream). Use the newline (`\n`) as a delimiter when reading.

Encoding and framing example
```
{"type": "HELLO", "data": {"player_name": "alice"}}\n
```

Message envelope
All messages follow this outer structure:

```json
{
  "type": "MESSAGE_TYPE",
  "data": { /* message-specific payload */ }
}
```

Fields
- type (string): the message type (see below).
- data (object): JSON object containing fields for that message type.

Message types and payloads

1) HELLO
- Purpose: initial greeting after TCP connect (optional). The server or client can use HELLO to advertise a name or version.
- Example:
```json
{ "type": "HELLO", "data": { "player_name": "alice", "version": "1.0" } }
```

2) JOIN
- Purpose: request to join/create a room.
- data:
  - room_id (optional): string. If omitted server may assign a room.
  - player_name: player's display name.
- Example:
```json
{ "type": "JOIN", "data": { "room_id": "room42", "player_name": "alice" } }
```

3) START
- Purpose: server notifies players that the game is starting and indicates who is X/O and who begins.
- data:
  - room_id: string
  - players: [{"player_id":"p1","player_name":"alice","symbol":"X"}, ...]
  - current_turn: player_id
- Example:
```json
{ "type": "START", "data": { "room_id": "room42", "players": [{"player_id":"p1","player_name":"alice","symbol":"X"},{"player_id":"p2","player_name":"bob","symbol":"O"}], "current_turn":"p1" } }
```

4) MOVE
- Purpose: client -> server message to make a move.
- data:
  - player_id: string
  - room_id: string
  - move: { "row": 0, "col": 2 }  // 0-based indices
- Example:
```json
{ "type": "MOVE", "data": { "player_id":"p1", "room_id":"room42", "move": {"row":0, "col":2} } }
```

5) STATE
- Purpose: server -> clients message that carries the current board state.
- data:
  - room_id: string
  - board: [ ["X","","O"], ["","X",""], ["","","O"] ]  // 3x3 array, empty string for empty
  - current_turn: player_id
- Example:
```json
{ "type":"STATE", "data": { "room_id":"room42", "board": [["X","","O"],["","X",""],["","","O"]], "current_turn":"p2" } }
```

6) WIN / DRAW
- Purpose: server announces game result.
- WIN data:
  - room_id: string
  - winner: player_id
  - board: final board
- DRAW data:
  - room_id: string
  - board: final board
- Examples:
```json
{ "type":"WIN", "data": { "room_id":"room42", "winner":"p1", "board": [["X","X","X"],["O","O",""],["","",""]] } }

{ "type":"DRAW", "data": { "room_id":"room42", "board": [["X","O","X"],["X","O","O"],["O","X","X"]] } }
```

7) ERROR
- Purpose: communicate problems (invalid move, protocol error, server-side error).
- data:
  - code: short string or number
  - message: human readable error description
- Example:
```json
{ "type":"ERROR", "data": { "code": "INVALID_MOVE", "message": "Cell already occupied" } }
```

Rules and notes
- All messages MUST be valid JSON and end with a single `\n` byte. Implementations MUST not send additional bytes after the `\n` for the same message.
- Use UTF-8 encoding.
- Keep messages compact but readable. Servers should validate required fields in `data` and respond with `ERROR` for malformed messages.
- The newline-based framing makes parsing simple: read until `\n`, then parse JSON.

Security and robustness
- Validate message sizes (avoid unbounded allocation). For example, reject messages larger than 64KB.
- Authenticate/authorize players in higher-level design if needed (not part of this simple protocol).

Implementation helper (Python)
See `game_protocol.py` in the repository for a `GameProtocol` helper class offering `send_message(sock, message_type, data)` and `receive_message()` methods that respect the newline framing and JSON encoding.

Example flow (client perspective)
1. Connect TCP to server
2. Send HELLO
3. Send JOIN
4. Wait for START
5. When it's your turn, send MOVE
6. Receive STATE updates; on WIN/DRAW, show results

Appendix: minimal example message sequence
```
{"type":"HELLO","data":{"player_name":"alice"}}\n
{"type":"JOIN","data":{"room_id":"room42","player_name":"alice"}}\n
// server responds later with START/STATE or ERROR messages
```

---
End of PROTOCOL.md
