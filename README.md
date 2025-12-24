# PyNetNexus - Network Programming Project

**Course:** CEN437 - Network Programming  
**Student Name:** Esra İclal Boğar  
**Student ID:** 2021555008  
**Date:** December 2025  

## 1. Project Overview
PyNetNexus is a complete network programming suite developed with Python 3. It fulfills all requirements of the Project 03 assignment by combining network diagnosis tools and a multiplayer game into a single integrated system.

The project consists of two main parts:
* **Part A (Network Toolkit):** A GUI-based application with tools like Port Scanner, Device Scanner, Web Crawler, and File Transfer.
* **Part B (Multiplayer Game):** A networked Tic-Tac-Toe game that uses a custom Application-Layer Protocol designed specifically for this project.

---

## 2. Requirements & Installation

### Prerequisites
* **Python 3.8** or higher is required.
* **Operating System:** Windows (Recommended), Linux, or macOS.

### External Libraries
Most features use the standard Python library (`socket`, `threading`, `tkinter`). However, the **Web Crawler** and **Wikipedia Fetcher** modules require external libraries.

To install them, open your terminal/command prompt and run:

```bash
pip install requests beautifulsoup4
```
## 3. Project File Structure

| File Name | Description |
| :--- | :--- |
| **`main.py`** | **Master Launcher.** The entry point of the project. It launches Part A or Part B components. |
| **`network_toolkit.py`** | **Part A Source Code.** Contains the GUI and logic for all 6 network tools (Scanners, Crawler, etc.). |
| **`game_server.py`** | **Part B Server.** Manages game logic, waits for 2 players, and enforces the rules. |
| **`game_client.py`** | **Part B Client.** The player interface. Connects to the server and displays the game board. |
| **`game_protocol.py`** | **Shared Library.** A helper class that handles JSON message framing and socket communication. |

---

## 4. How to Run

### Recommended Method: Master Launcher
You can run the entire project from a single menu:

1.  Open your terminal in the project folder.
2.  Run the following command:
    ```bash
    python main.py
    ```
3.  A menu will appear:
    * Click **"Network Toolkit"** to use network tools.
    * Click **"Game Server"** to start the hosting server (opens in a new window).
    * Click **"Game Client"** to open the game window (open this twice to play against yourself).

### Alternative Method: Running Individually
You can also run each script separately:
```bash
python network_toolkit.py
python game_server.py
python game_client.py