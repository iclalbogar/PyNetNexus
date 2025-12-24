#!/usr/bin/env python3
"""
Network Toolkit - Simple Tkinter GUI + Background UDP Broadcast Listener

Features:
- 5 independent module buttons.
- A UDP broadcast listener running in the background (using threads).
- Incoming messages are listed on the main screen.
- Option to show popup notifications.
- A text box to send broadcast messages to the network.

Usage:
    python network_toolkit.py

Default port: 37020
"""
import socket
import threading
import queue
import tkinter as tk
from tkinter import ttk
import tkinter.messagebox as mb
from datetime import datetime
import concurrent.futures
import subprocess
import platform
import ipaddress
import urllib.parse
import os
import sys
from tkinter import filedialog
import tkinter.scrolledtext as scrolledtext

# Check for optional libraries
try:
    import requests
    HAVE_REQUESTS = True
except Exception:
    HAVE_REQUESTS = False

try:
    from bs4 import BeautifulSoup
    HAVE_BS4 = True
except Exception:
    HAVE_BS4 = False


LISTEN_PORT = 37020

# -------------------------------------------------------------------------
# Helper Functions
# -------------------------------------------------------------------------

def udp_listener(msg_queue: queue.Queue, stop_event: threading.Event, port: int = LISTEN_PORT):
    """
    UDP broadcast listener running in the background.
    It puts received packets into msg_queue as (timestamp, addr, text).
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind(("", port))
    except Exception as e:
        msg_queue.put((datetime.now(), None, f"[Listener bind error] {e}"))
        sock.close()
        return

    sock.settimeout(1.0)
    msg_queue.put((datetime.now(), None, f"Listener started on port {port}"))

    while not stop_event.is_set():
        try:
            data, addr = sock.recvfrom(65536)
            text = None
            try:
                text = data.decode(errors="replace")
            except Exception:
                text = repr(data)
            msg_queue.put((datetime.now(), addr, text))
        except socket.timeout:
            continue
        except Exception as e:
            msg_queue.put((datetime.now(), None, f"[Listener error] {e}"))
            break

    sock.close()
    msg_queue.put((datetime.now(), None, "Listener stopped"))


def _try_connect_port(host: str, port: int, timeout: float = 0.5) -> bool:
    """Helper function to check if a port is open."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((host, port))
        return True
    except Exception:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass


def port_scan_worker(target: str, ports: list, result_queue: queue.Queue, stop_event: threading.Event, workers: int = 100):
    """
    Scans ports on the target IP.
    """
    def scan_port(p):
        if stop_event.is_set():
            return None
        if _try_connect_port(target, p, timeout=0.4):
            try:
                svc = socket.getservbyport(p)
            except Exception:
                svc = "unknown"
            result_queue.put(("open", p, svc))

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futures = [ex.submit(scan_port, p) for p in ports]
        try:
            for f in concurrent.futures.as_completed(futures):
                if stop_event.is_set():
                    break
        except Exception as e:
            result_queue.put(("error", str(e)))

    result_queue.put(("done",))


def device_scan_worker(hosts: list, result_queue: queue.Queue, stop_event: threading.Event, use_ping: bool = True, workers: int = 200):
    """
    Scans a list of IP addresses to check if they are active.
    """
    def ping_host(ip: str):
        if stop_event.is_set():
            return None
        # Use ICMP ping if enabled
        if use_ping:
            plat = platform.system()
            if plat == "Windows":
                cmd = ["ping", "-n", "1", "-w", "500", ip]
            else:
                cmd = ["ping", "-c", "1", "-W", "1", ip]
            try:
                res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if res.returncode == 0:
                    result_queue.put(("alive", ip))
                    return
            except Exception:
                pass

        # Fallback: try common TCP ports
        for p in (80, 443, 22, 3389):
            if stop_event.is_set():
                return None
            if _try_connect_port(ip, p, timeout=0.3):
                result_queue.put(("alive", ip))
                return

        result_queue.put(("dead", ip))

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futures = [ex.submit(ping_host, h) for h in hosts]
        try:
            for f in concurrent.futures.as_completed(futures):
                if stop_event.is_set():
                    break
        except Exception as e:
            result_queue.put(("error", str(e)))

    result_queue.put(("done",))


# -------------------------------------------------------------------------
# Dialog Classes (Must be defined BEFORE NetworkToolkitApp)
# -------------------------------------------------------------------------

class PortScannerDialog(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Port Scanner")
        self.parent = parent
        self.result_queue = queue.Queue()
        self.stop_event = threading.Event()
        self.worker_thread = None

        ttk.Label(self, text="Target IP or hostname:").pack(anchor=tk.W, padx=8, pady=(8, 0))
        self.target_entry = ttk.Entry(self)
        self.target_entry.pack(fill=tk.X, padx=8, pady=4)
        self.target_entry.insert(0, "127.0.0.1")

        ttk.Label(self, text="Ports (e.g. 1-1024 or comma list):").pack(anchor=tk.W, padx=8)
        self.ports_entry = ttk.Entry(self)
        self.ports_entry.pack(fill=tk.X, padx=8, pady=4)
        self.ports_entry.insert(0, "1-1024")

        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill=tk.X, padx=8, pady=6)
        ttk.Button(btn_frame, text="Start Scan", command=self.start_scan).pack(side=tk.LEFT)
        ttk.Button(btn_frame, text="Stop", command=self.stop_scan).pack(side=tk.LEFT, padx=6)

        self.listbox = tk.Listbox(self, height=12)
        self.listbox.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(200, self._poll_results)

    def _parse_ports(self, text: str):
        text = text.strip()
        ports = set()
        for part in text.split(','):
            part = part.strip()
            if not part:
                continue
            if '-' in part:
                a, b = part.split('-', 1)
                try:
                    a = int(a); b = int(b)
                    for p in range(max(1, a), min(65535, b) + 1):
                        ports.add(p)
                except Exception:
                    continue
            else:
                try:
                    ports.add(int(part))
                except Exception:
                    continue
        return sorted(ports)

    def start_scan(self):
        if self.worker_thread and self.worker_thread.is_alive():
            mb.showinfo("Scan running", "A scan is already in progress")
            return
        target = self.target_entry.get().strip()
        if not target:
            mb.showwarning("Input required", "Please enter target IP or hostname")
            return
        ports = self._parse_ports(self.ports_entry.get())
        if not ports:
            mb.showwarning("Ports", "No valid ports parsed")
            return
        self.listbox.delete(0, tk.END)
        self.stop_event.clear()
        self.worker_thread = threading.Thread(target=port_scan_worker, args=(target, ports, self.result_queue, self.stop_event), daemon=True)
        self.worker_thread.start()

    def stop_scan(self):
        self.stop_event.set()

    def _poll_results(self):
        while True:
            try:
                item = self.result_queue.get_nowait()
            except queue.Empty:
                break
            if not item:
                continue
            tag = item[0]
            if tag == 'open':
                _, port, svc = item
                self.listbox.insert(tk.END, f"Open: {port} ({svc})")
            elif tag == 'error':
                _, err = item
                self.listbox.insert(tk.END, f"Error: {err}")
            elif tag == 'done':
                self.listbox.insert(tk.END, "Scan complete")

        self.after(200, self._poll_results)

    def _on_close(self):
        self.stop_scan()
        self.destroy()


class DeviceScannerDialog(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Device Scanner")
        self.parent = parent
        self.result_queue = queue.Queue()
        self.stop_event = threading.Event()
        self.worker_thread = None

        ttk.Label(self, text="Network (CIDR) or base IP (e.g. 192.168.1.0/24):").pack(anchor=tk.W, padx=8, pady=(8, 0))
        self.network_entry = ttk.Entry(self)
        self.network_entry.pack(fill=tk.X, padx=8, pady=4)
        self.network_entry.insert(0, "192.168.1.0/24")

        ttk.Label(self, text="Start-End (optional, e.g. 1-254):").pack(anchor=tk.W, padx=8)
        self.range_entry = ttk.Entry(self)
        self.range_entry.pack(fill=tk.X, padx=8, pady=4)
        self.range_entry.insert(0, "1-254")

        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill=tk.X, padx=8, pady=6)
        ttk.Button(btn_frame, text="Start Scan", command=self.start_scan).pack(side=tk.LEFT)
        ttk.Button(btn_frame, text="Stop", command=self.stop_scan).pack(side=tk.LEFT, padx=6)

        self.listbox = tk.Listbox(self, height=14)
        self.listbox.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(300, self._poll_results)

    def _hosts_from_inputs(self):
        text = self.network_entry.get().strip()
        rng = self.range_entry.get().strip()
        hosts = []
        # Try CIDR notation first
        try:
            net = ipaddress.ip_network(text, strict=False)
            for ip in net.hosts():
                hosts.append(str(ip))
            return hosts
        except Exception:
            pass

        # Manual range parsing
        if text.count('.') == 3:
            base = '.'.join(text.split('.')[:3])
        elif text.count('.') == 2:
            base = text
        else:
            base = text

        start = 1; end = 254
        if '-' in rng:
            try:
                a, b = rng.split('-', 1)
                start = int(a); end = int(b)
            except Exception:
                pass

        for i in range(max(1, start), min(254, end) + 1):
            hosts.append(f"{base}.{i}")
        return hosts

    def start_scan(self):
        if self.worker_thread and self.worker_thread.is_alive():
            mb.showinfo("Scan running", "A scan is already in progress")
            return
        hosts = self._hosts_from_inputs()
        if not hosts:
            mb.showwarning("Input", "No hosts parsed from inputs")
            return
        self.listbox.delete(0, tk.END)
        self.stop_event.clear()
        self.worker_thread = threading.Thread(target=device_scan_worker, args=(hosts, self.result_queue, self.stop_event), daemon=True)
        self.worker_thread.start()

    def stop_scan(self):
        self.stop_event.set()

    def _poll_results(self):
        while True:
            try:
                item = self.result_queue.get_nowait()
            except queue.Empty:
                break
            if not item:
                continue
            tag = item[0]
            if tag == 'alive':
                _, ip = item
                self.listbox.insert(tk.END, f"Alive: {ip}")
            elif tag == 'error':
                _, err = item
                self.listbox.insert(tk.END, f"Error: {err}")
            elif tag == 'done':
                self.listbox.insert(tk.END, "Scan complete")

        self.after(300, self._poll_results)

    def _on_close(self):
        self.stop_scan()
        self.destroy()


class FileTransferDialog(tk.Toplevel):
    HEADER_LEN = 10

    def __init__(self, parent):
        super().__init__(parent)
        self.title("File Transfer")
        self.parent = parent
        self.server_socket = None
        self.server_thread = None
        self.server_stop = threading.Event()

        nb = ttk.Notebook(self)
        nb.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        # Server tab
        server_frame = ttk.Frame(nb)
        nb.add(server_frame, text="Server (Share Files)")

        s_row = ttk.Frame(server_frame)
        s_row.pack(fill=tk.X, pady=4, padx=8)
        ttk.Label(s_row, text="Port:").pack(side=tk.LEFT)
        self.server_port_entry = ttk.Entry(s_row, width=8)
        self.server_port_entry.pack(side=tk.LEFT, padx=6)
        self.server_port_entry.insert(0, "5001")
        self.server_start_btn = ttk.Button(s_row, text="Start Server", command=self.start_server)
        self.server_start_btn.pack(side=tk.LEFT, padx=6)
        self.server_stop_btn = ttk.Button(s_row, text="Stop Server", command=self.stop_server)
        self.server_stop_btn.pack(side=tk.LEFT, padx=6)

        ttk.Label(server_frame, text="Shared files in 'shared_files' folder:").pack(anchor=tk.W, padx=8)
        self.shared_listbox = tk.Listbox(server_frame, height=10)
        self.shared_listbox.pack(fill=tk.BOTH, expand=True, padx=8, pady=6)
        self.server_status = tk.StringVar(value="Server stopped")
        ttk.Label(server_frame, textvariable=self.server_status).pack(fill=tk.X, padx=8, pady=(0,8))

        # Client tab
        client_frame = ttk.Frame(nb)
        nb.add(client_frame, text="Client (Download Files)")

        c_row = ttk.Frame(client_frame)
        c_row.pack(fill=tk.X, pady=4, padx=8)
        ttk.Label(c_row, text="Host:").pack(side=tk.LEFT)
        self.client_host_entry = ttk.Entry(c_row, width=18)
        self.client_host_entry.pack(side=tk.LEFT, padx=6)
        self.client_host_entry.insert(0, "127.0.0.1")
        ttk.Label(c_row, text="Port:").pack(side=tk.LEFT)
        self.client_port_entry = ttk.Entry(c_row, width=6)
        self.client_port_entry.pack(side=tk.LEFT, padx=6)
        self.client_port_entry.insert(0, "5001")
        self.client_connect_btn = ttk.Button(c_row, text="Connect", command=self.client_connect)
        self.client_connect_btn.pack(side=tk.LEFT, padx=6)

        self.client_listbox = tk.Listbox(client_frame, height=12)
        self.client_listbox.pack(fill=tk.BOTH, expand=True, padx=8, pady=6)
        dl_row = ttk.Frame(client_frame)
        dl_row.pack(fill=tk.X, padx=8, pady=(0,8))
        self.download_btn = ttk.Button(dl_row, text="Download", command=self.download_selected)
        self.download_btn.pack(side=tk.LEFT)
        self.client_status = tk.StringVar(value="Not connected")
        ttk.Label(dl_row, textvariable=self.client_status).pack(side=tk.LEFT, padx=8)

        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # Create folders if they don't exist
        os.makedirs('shared_files', exist_ok=True)
        os.makedirs('downloads', exist_ok=True)
        self._refresh_shared_files()

        self.client_sock = None

    def _refresh_shared_files(self):
        self.shared_listbox.delete(0, tk.END)
        try:
            files = [f for f in os.listdir('shared_files') if os.path.isfile(os.path.join('shared_files', f))]
            for fn in files:
                self.shared_listbox.insert(tk.END, fn)
        except Exception as e:
            self.shared_listbox.insert(tk.END, f"Error listing shared_files: {e}")

    # --- Server methods ---
    def start_server(self):
        if self.server_thread and self.server_thread.is_alive():
            mb.showinfo('Server', 'Server already running')
            return
        try:
            port = int(self.server_port_entry.get())
        except Exception:
            mb.showwarning('Port', 'Invalid port')
            return
        self.server_stop.clear()
        self.server_thread = threading.Thread(target=self._server_thread, args=(port,), daemon=True)
        self.server_thread.start()
        self.server_status.set(f"Server listening on port {port}")
        self._refresh_shared_files()

    def stop_server(self):
        self.server_stop.set()
        try:
            if self.server_socket:
                self.server_socket.close()
        except Exception:
            pass
        self.server_status.set('Server stopped')

    def _server_thread(self, port: int):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(('', port))
            sock.listen(5)
            sock.settimeout(1.0)
            self.server_socket = sock
            while not self.server_stop.is_set():
                try:
                    client, addr = sock.accept()
                except socket.timeout:
                    continue
                threading.Thread(target=self._handle_client, args=(client, addr), daemon=True).start()
        except Exception as e:
            self.server_status.set(f"Server error: {e}")
        finally:
            try:
                sock.close()
            except Exception:
                pass

    def _handle_client(self, client: socket.socket, addr):
        try:
            files = [f for f in os.listdir('shared_files') if os.path.isfile(os.path.join('shared_files', f))]
            data = '\n'.join(files)
            b = data.encode('utf-8')
            header = f"{len(b):0{self.HEADER_LEN}d}".encode()
            client.sendall(header + b)
            
            # Wait for filename request
            h = self._recv_all(client, self.HEADER_LEN)
            if not h:
                client.close(); return
            name_len = int(h.decode())
            name_b = self._recv_all(client, name_len)
            if not name_b:
                client.close(); return
            filename = name_b.decode('utf-8')
            filepath = os.path.join('shared_files', filename)
            
            if not os.path.isfile(filepath):
                # Send size 0 if file not found
                client.sendall(f"{0:0{self.HEADER_LEN}d}".encode())
                client.close(); return
            
            size = os.path.getsize(filepath)
            client.sendall(f"{size:0{self.HEADER_LEN}d}".encode())
            
            with open(filepath, 'rb') as fh:
                while True:
                    chunk = fh.read(8192)
                    if not chunk:
                        break
                    client.sendall(chunk)
        except Exception:
            try:
                client.close()
            except Exception:
                pass

    def _recv_all(self, sock, n):
        buf = b''
        try:
            while len(buf) < n:
                chunk = sock.recv(n - len(buf))
                if not chunk:
                    return None
                buf += chunk
        except Exception:
            return None
        return buf

    # --- Client methods ---
    def client_connect(self):
        host = self.client_host_entry.get().strip()
        try:
            port = int(self.client_port_entry.get())
        except Exception:
            mb.showwarning('Port', 'Invalid port')
            return
        threading.Thread(target=self._client_thread, args=(host, port), daemon=True).start()

    def _client_thread(self, host, port):
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5.0)
            sock.connect((host, port))
            
            # Receive file list
            h = self._recv_all(sock, self.HEADER_LEN)
            if not h:
                self._set_client_status('Failed to receive file list')
                return
            length = int(h.decode())
            b = self._recv_all(sock, length)
            if b is None:
                self._set_client_status('Failed to receive file list data')
                return
            data = b.decode('utf-8')
            files = data.split('\n') if data else []
            
            self.after(0, lambda: self._populate_client_list(files))
            
            self.client_sock = sock
            self._set_client_status('Connected')
        except Exception as e:
            self._set_client_status(f'Connect error: {e}')

    def _populate_client_list(self, files):
        self.client_listbox.delete(0, tk.END)
        for f in files:
            self.client_listbox.insert(tk.END, f)

    def _set_client_status(self, text):
        self.client_status.set(text)

    def download_selected(self):
        sel = self.client_listbox.curselection()
        if not sel:
            mb.showwarning('Select', 'Select a file to download')
            return
        filename = self.client_listbox.get(sel[0])
        if not self.client_sock:
            mb.showwarning('Not connected', 'No connection to server')
            return
        threading.Thread(target=self._download_worker, args=(filename,), daemon=True).start()

    def _download_worker(self, filename):
        try:
            # Send filename with header
            bname = filename.encode('utf-8')
            header = f"{len(bname):0{self.HEADER_LEN}d}".encode()
            self.client_sock.sendall(header + bname)
            
            # Receive file size
            h = self._recv_all(self.client_sock, self.HEADER_LEN)
            if not h:
                self._set_client_status('Failed to receive file size')
                return
            size = int(h.decode())
            if size == 0:
                self._set_client_status('File not found on server')
                return
            
            remaining = size
            outpath = os.path.join('downloads', filename)
            with open(outpath, 'wb') as fh:
                while remaining > 0:
                    chunk = self.client_sock.recv(min(8192, remaining))
                    if not chunk:
                        break
                    fh.write(chunk)
                    remaining -= len(chunk)
            
            if remaining == 0:
                self._set_client_status(f'Downloaded: {outpath}')
            else:
                self._set_client_status('Download incomplete')
        except Exception as e:
            self._set_client_status(f'Download error: {e}')

    def _on_close(self):
        self.stop_server()
        try:
            if self.client_sock:
                self.client_sock.close()
        except Exception:
            pass
        self.destroy()


class WebCrawlerDialog(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Web Crawler")
        self.parent = parent
        self.result_queue = queue.Queue()
        self.stop_event = threading.Event()
        self.worker_thread = None

        ttk.Label(self, text="Start URL:").pack(anchor=tk.W, padx=8, pady=(8, 0))
        self.url_entry = ttk.Entry(self)
        self.url_entry.pack(fill=tk.X, padx=8, pady=4)
        self.url_entry.insert(0, "https://")

        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill=tk.X, padx=8, pady=6)
        ttk.Button(btn_frame, text="Scan", command=self.start_scan).pack(side=tk.LEFT)
        ttk.Button(btn_frame, text="Stop", command=self.stop_scan).pack(side=tk.LEFT, padx=6)
        ttk.Button(btn_frame, text="Download Selected", command=self.download_selected).pack(side=tk.LEFT, padx=6)

        self.listbox = tk.Listbox(self, height=12, selectmode=tk.EXTENDED)
        self.listbox.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(300, self._poll_results)

    def start_scan(self):
        if not HAVE_REQUESTS or not HAVE_BS4:
            mb.showerror("Missing libraries", "This feature requires 'requests' and 'beautifulsoup4'.")
            return
        if self.worker_thread and self.worker_thread.is_alive():
            mb.showinfo("Scan running", "A scan is already in progress")
            return
        url = self.url_entry.get().strip()
        if not url:
            mb.showwarning("Input required", "Please enter a start URL")
            return
        self.listbox.delete(0, tk.END)
        self.stop_event.clear()
        self.worker_thread = threading.Thread(target=self._scan_worker, args=(url,), daemon=True)
        self.worker_thread.start()

    def stop_scan(self):
        self.stop_event.set()

    def _scan_worker(self, url: str):
        try:
            resp = requests.get(url, timeout=6)
            if resp.status_code != 200:
                self.result_queue.put(("error", f"HTTP {resp.status_code} for {url}"))
                self.result_queue.put(("done",))
                return

            soup = BeautifulSoup(resp.text, "html.parser")
            seen = set()
            for a in soup.find_all('a', href=True):
                href = a['href']
                if href.startswith('#') or href.lower().startswith('javascript:') or href.lower().startswith('mailto:'):
                    continue
                full = urllib.parse.urljoin(url, href)
                if full not in seen:
                    seen.add(full)
                    self.result_queue.put(("found", full))
        except Exception as e:
            self.result_queue.put(("error", str(e)))
        finally:
            self.result_queue.put(("done",))

    def _poll_results(self):
        while True:
            try:
                item = self.result_queue.get_nowait()
            except queue.Empty:
                break
            if not item:
                continue
            tag = item[0]
            if tag == 'found':
                _, url = item
                self.listbox.insert(tk.END, url)
            elif tag == 'error':
                _, err = item
                self.listbox.insert(tk.END, f"Error: {err}")
            elif tag == 'done':
                self.listbox.insert(tk.END, "Scan complete")

        self.after(300, self._poll_results)

    def download_selected(self):
        if not HAVE_REQUESTS:
            mb.showerror("Missing library", "This feature requires 'requests'.")
            return
        sel = self.listbox.curselection()
        if not sel:
            mb.showwarning("Select", "Please select items to download")
            return
        folder = filedialog.askdirectory(title="Select download folder")
        if not folder:
            return
        urls = [self.listbox.get(i) for i in sel]
        threading.Thread(target=self._download_worker, args=(urls, folder), daemon=True).start()

    def _download_worker(self, urls, folder):
        for u in urls:
            try:
                local_name = os.path.basename(urllib.parse.urlparse(u).path) or 'download'
                target_path = os.path.join(folder, local_name)
                with requests.get(u, stream=True, timeout=8) as r:
                    r.raise_for_status()
                    with open(target_path, 'wb') as fh:
                        for chunk in r.iter_content(chunk_size=8192):
                            if chunk:
                                fh.write(chunk)
                self.listbox.insert(tk.END, f"Saved: {target_path}")
            except Exception as e:
                self.listbox.insert(tk.END, f"Failed: {u} -> {e}")

    def _on_close(self):
        self.stop_scan()
        self.destroy()


class WikiFetcherDialog(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Wikipedia Fetcher")
        self.parent = parent
        self.result_queue = queue.Queue()
        self.stop_event = threading.Event()
        self.worker_thread = None

        ttk.Label(self, text="Topic:").pack(anchor=tk.W, padx=8, pady=(8, 0))
        self.topic_entry = ttk.Entry(self)
        self.topic_entry.pack(fill=tk.X, padx=8, pady=4)
        self.topic_entry.insert(0, "Python (programming language)")

        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill=tk.X, padx=8, pady=6)
        ttk.Button(btn_frame, text="Fetch Summary", command=self.start_fetch).pack(side=tk.LEFT)

        self.text = scrolledtext.ScrolledText(self, height=12, wrap=tk.WORD)
        self.text.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(200, self._poll_result)

    def start_fetch(self):
        if not HAVE_REQUESTS:
            mb.showerror("Missing library", "This feature requires 'requests'.")
            return
        if self.worker_thread and self.worker_thread.is_alive():
            mb.showinfo("Fetch running", "A fetch is already in progress")
            return
        topic = self.topic_entry.get().strip()
        if not topic:
            mb.showwarning("Input required", "Please enter a topic")
            return
        self.text.delete('1.0', tk.END)
        self.worker_thread = threading.Thread(target=self._fetch_worker, args=(topic,), daemon=True)
        self.worker_thread.start()

    def _fetch_worker(self, topic: str):
        try:
            safe = urllib.parse.quote(topic)
            url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{safe}"
            headers = {'User-Agent': 'MyNetworkProject/1.0 (student@example.com)'}
            resp = requests.get(url, timeout=6, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            summary = data.get('extract') or data.get('description') or 'No summary found.'
            self.result_queue.put(("summary", summary))
        except Exception as e:
            self.result_queue.put(("error", str(e)))

    def _poll_result(self):
        while True:
            try:
                item = self.result_queue.get_nowait()
            except queue.Empty:
                break
            if not item:
                continue
            tag = item[0]
            if tag == 'summary':
                _, txt = item
                self.text.insert(tk.END, txt)
            elif tag == 'error':
                _, err = item
                self.text.insert(tk.END, f"Error: {err}")
        
        self.after(200, self._poll_result)

    def _on_close(self):
        self.stop_event.set()
        self.destroy()


# -------------------------------------------------------------------------
# Main Application (Defined LAST to see all Dialog classes)
# -------------------------------------------------------------------------

class NetworkToolkitApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Network Toolkit")
        self.geometry("800x480")

        # Threading and queue setup
        self.msg_queue = queue.Queue()
        self.stop_event = threading.Event()
        self.listener_thread = None

        # UI variables
        self.show_popups = tk.BooleanVar(value=False)

        # Check if libraries are installed
        def _try_import_deps():
            global HAVE_REQUESTS, HAVE_BS4
            try:
                __import__("requests")
                HAVE_REQUESTS = True
            except Exception:
                HAVE_REQUESTS = False
            try:
                __import__("bs4")
                HAVE_BS4 = True
            except Exception:
                HAVE_BS4 = False

        _try_import_deps()
        if not (HAVE_REQUESTS and HAVE_BS4):
            ask = mb.askyesno("Missing libraries", "Web Crawler and Wikipedia features require 'requests' and 'beautifulsoup4'.\nDo you want to install them now?\n" + sys.executable)
            if ask:
                try:
                    subprocess.run([sys.executable, "-m", "pip", "install", "requests", "beautifulsoup4"], check=True)
                    _try_import_deps()
                    if not (HAVE_REQUESTS and HAVE_BS4):
                        mb.showerror("Install failed", "Could not import libraries after installation.")
                except Exception as e:
                    mb.showerror("Install error", f"Failed to install libraries: {e}")

        self._build_ui()

        # Start the listener thread
        self._start_listener()

        # Start checking the message queue
        self.after(200, self._poll_queue)

        # Handle window close event
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        # Left side: Module buttons
        left = ttk.Frame(self)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=8, pady=8)

        ttk.Label(left, text="Modules", font=(None, 12, "bold")).pack(pady=(0, 6))
        module_labels = [
            "Port Scanner",
            "Device Scanner",
            "Web Crawler",
            "Wikipedia Fetcher",
            "File Transfer",
        ]
        for i, label in enumerate(module_labels, start=1):
            b = ttk.Button(left, text=label, width=18, command=lambda i=i: self._module_clicked(i))
            b.pack(pady=4)

        # Right side: Messages and input area
        right = ttk.Frame(self)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=8, pady=8)

        # Top part: Message list
        lbl = ttk.Label(right, text="Incoming messages", font=(None, 11, "bold"))
        lbl.pack(anchor=tk.W)

        list_frame = ttk.Frame(right)
        list_frame.pack(fill=tk.BOTH, expand=True)

        self.msg_listbox = tk.Listbox(list_frame, height=15)
        self.msg_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.msg_listbox.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.msg_listbox.config(yscrollcommand=scrollbar.set)

        # Bottom part: Send message area
        send_frame = ttk.Frame(right)
        send_frame.pack(fill=tk.X, pady=(8, 0))

        ttk.Label(send_frame, text="Broadcast message:").pack(anchor=tk.W)
        row = ttk.Frame(send_frame)
        row.pack(fill=tk.X, pady=4)
        self.send_entry = ttk.Entry(row)
        self.send_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        send_btn = ttk.Button(row, text="Send Broadcast", command=self._send_broadcast_click)
        send_btn.pack(side=tk.LEFT)

        bottom_row = ttk.Frame(right)
        bottom_row.pack(fill=tk.X, pady=(6, 0))
        ttk.Checkbutton(bottom_row, text="Show popups for incoming messages", variable=self.show_popups).pack(side=tk.LEFT)

        # Status bar
        self.status_var = tk.StringVar(value="Ready")
        status = ttk.Label(self, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status.pack(side=tk.BOTTOM, fill=tk.X)

    def _module_clicked(self, idx: int):
        # Open the selected module window
        if idx == 1:
            PortScannerDialog(self)
        elif idx == 2:
            DeviceScannerDialog(self)
        elif idx == 3:
            WebCrawlerDialog(self)
        elif idx == 4:
            WikiFetcherDialog(self)
        elif idx == 5:
            FileTransferDialog(self)
        else:
            mb.showinfo("Module", f"Module {idx} is not implemented.")

    def _start_listener(self):
        if self.listener_thread and self.listener_thread.is_alive():
            return
        self.listener_thread = threading.Thread(target=udp_listener, args=(self.msg_queue, self.stop_event, LISTEN_PORT), daemon=True)
        self.listener_thread.start()
        self.status_var.set(f"Listener starting on port {LISTEN_PORT}...")

    def _poll_queue(self):
        # Check for new messages in the queue
        while True:
            try:
                ts, addr, text = self.msg_queue.get_nowait()
            except queue.Empty:
                break
            
            timestr = ts.strftime("%H:%M:%S") if ts else ""
            if addr:
                addr_str = f"{addr[0]}:{addr[1]}"
            else:
                addr_str = ""
            display = f"[{timestr}] {addr_str} {text}"
            self.msg_listbox.insert(tk.END, display)
            # Auto-scroll to the bottom
            self.msg_listbox.yview_moveto(1.0)

            if self.show_popups.get():
                # Show a small popup window
                self._show_toplevel_popup(display)

            self.status_var.set(f"Last message: {timestr} from {addr_str}")

        # Schedule the next check
        self.after(200, self._poll_queue)

    def _show_toplevel_popup(self, message: str, duration_ms: int = 3500):
        win = tk.Toplevel(self)
        win.title("Incoming message")
        win.attributes("-topmost", True)
        
        lbl = ttk.Label(win, text=message, wraplength=400, justify=tk.LEFT)
        lbl.pack(padx=8, pady=8)
        
        # Center the popup relative to the main window
        win.update_idletasks()
        x = self.winfo_x() + 40
        y = self.winfo_y() + 40
        win.geometry(f"+{x}+{y}")
        
        # Close automatically after some time
        win.after(duration_ms, win.destroy)

    def _send_broadcast_click(self):
        text = self.send_entry.get().strip()
        if not text:
            mb.showwarning("Empty message", "Please type a message to broadcast.")
            return
        try:
            self._send_broadcast(text)
            self.status_var.set(f"Broadcast sent ({len(text)} bytes)")
        except Exception as e:
            mb.showerror("Send error", f"Error sending broadcast: {e}")

    def _send_broadcast(self, message: str, port: int = LISTEN_PORT):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.settimeout(2.0)
        try:
            # Send to all devices on the network
            sock.sendto(message.encode(), ("<broadcast>", port))
        finally:
            sock.close()

    def _on_close(self):
        # Stop the listener and close the app
        if mb.askyesno("Exit", "Are you sure you want to quit?"):
            self.status_var.set("Stopping listener...")
            self.stop_event.set()
            if self.listener_thread:
                self.listener_thread.join(timeout=2.0)
            self.destroy()


if __name__ == "__main__":
    app = NetworkToolkitApp()
    app.mainloop()