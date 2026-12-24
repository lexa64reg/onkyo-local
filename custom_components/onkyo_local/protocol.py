"""Small, dependency-free eISCP transport for an Onkyo network receiver."""

from __future__ import annotations

import queue
import re
import select
import socket
import struct
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Callable

from .processing import PROCESSING_QUERIES

PORT = 60128
HEADER = struct.Struct(">4sIIB3x")
MAX_PAYLOAD = 1_048_576
STATUS_COMMANDS = ("PWRQSTN", "MVLQSTN", "AMTQSTN", "SLIQSTN")
AUDIO_STATUS_COMMANDS = ("TFRQSTN", "CTLQSTN", "SWLQSTN", "MOTQSTN", "LMDQSTN", "IFAQSTN", *PROCESSING_QUERIES)


def packet(command: str, *, discovery: bool = False) -> bytes:
    if not re.fullmatch(r"[A-Z0-9+.-]{3,64}", command):
        raise ValueError("Invalid ISCP command")
    payload = ("!x" + command if discovery else "!1" + command + "\r").encode("ascii")
    return HEADER.pack(b"ISCP", HEADER.size, len(payload), 1) + payload


class Decoder:
    """Handle fragmented TCP headers, fragmented payloads and merged packets."""

    def __init__(self) -> None:
        self.buffer = bytearray()

    def feed(self, data: bytes) -> list[str]:
        self.buffer.extend(data)
        messages = []
        while len(self.buffer) >= HEADER.size:
            magic, head_size, size, version = HEADER.unpack_from(self.buffer)
            if magic != b"ISCP" or version != 1:
                raise ValueError("Invalid eISCP header")
            if not HEADER.size <= head_size <= 1024 or not 1 <= size <= MAX_PAYLOAD:
                raise ValueError("Invalid eISCP packet size")
            total = head_size + size
            if len(self.buffer) < total:
                break
            body = bytes(self.buffer[head_size:total]).rstrip(b"\x00\x1a\r\n")
            del self.buffer[:total]
            if not body.startswith(b"!1"):
                continue
            messages.append(body[2:].decode("utf-8", errors="replace"))
        return messages


@dataclass(frozen=True)
class Receiver:
    host: str
    port: int = PORT
    model: str = "Onkyo"


def discover(timeout: float = 3.0) -> list[Receiver]:
    """Send the vendor discovery query on local IPv4 interfaces; no subnet scan."""
    addresses = {"0.0.0.0"}
    try:
        addresses.update(item[4][0] for item in socket.getaddrinfo(
            socket.gethostname(), None, socket.AF_INET, socket.SOCK_DGRAM
        ))
    except OSError:
        pass
    sockets = []
    failures = []
    found = {}
    try:
        for address in sorted(addresses):
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                sock.bind((address, 0))
                sock.setblocking(False)
                sock.sendto(packet("ECNQSTN", discovery=True), ("255.255.255.255", PORT))
                sockets.append(sock)
            except OSError as exc:
                failures.append(exc)
                sock.close()
        if not sockets and failures:
            raise failures[0]
        deadline = time.monotonic() + timeout
        while sockets and time.monotonic() < deadline:
            ready, _, _ = select.select(sockets, [], [], max(0, deadline - time.monotonic()))
            for sock in ready:
                try:
                    data, peer = sock.recvfrom(65536)
                    messages = Decoder().feed(data)
                except (OSError, ValueError):
                    continue
                for message in messages:
                    match = re.match(r"ECN([^/]+)/([0-9]+)/", message)
                    if match and 1 <= int(match[2]) <= 65535:
                        receiver = Receiver(peer[0], int(match[2]), match[1])
                        found[(receiver.host, receiver.port)] = receiver
        return sorted(found.values(), key=lambda item: (item.model, item.host))
    finally:
        for sock in sockets:
            sock.close()


def receiver_info(xml: str) -> tuple[str, list[tuple[str, str]], list[tuple[str, str]]]:
    """Read the actual main-zone input names and supported listening controls."""
    root = ET.fromstring(xml)
    device = root if root.tag == "device" else root.find("device")
    if device is None:
        raise ValueError("Receiver information is missing")
    inputs = []
    for selector in device.findall("selectorlist/selector"):
        code = selector.get("id", "").upper()
        try:
            main_zone = int(selector.get("zone", "01"), 16) & 1
        except ValueError:
            continue
        if selector.get("value") == "1" and main_zone and re.fullmatch(r"[0-9A-F]{2}", code):
            inputs.append((code, selector.get("name") or code))
    modes = []
    for control in device.findall("controllist/control"):
        name = control.get("id", "")
        code = control.get("code", "").upper()
        if name.startswith("LMD ") and control.get("value") == "1" and re.fullmatch(r"[A-Z0-9]+", code):
            modes.append((code, name.removeprefix("LMD ")))
    return device.findtext("model") or device.get("id") or "Onkyo", inputs, modes


def audio_controls(xml: str) -> dict[str, dict[str, str]]:
    """Return enabled audio controls and the receiver's actual limits."""
    root = ET.fromstring(xml)
    device = root if root.tag == "device" else root.find("device")
    if device is None:
        raise ValueError("Receiver information is missing")
    names = {"Bass", "Treble", "Center Level", "Subwoofer Level", "Music Optimizer"}
    return {
        control.get("id"): dict(control.attrib)
        for control in device.findall("controllist/control")
        if control.get("id") in names and control.get("value") == "1"
        and control.get("zone", "1") == "1"
    }


def audio_levels(message: str) -> dict[str, int]:
    """Decode the NR575E's signed hexadecimal dB replies, e.g. CTL+06."""
    number = r"[+-]?[0-9A-Fa-f]{1,3}"
    if message.startswith("TFR"):
        match = re.fullmatch(rf"TFRB({number})T({number})", message)
        if match:
            return {"bass": int(match[1], 16), "treble": int(match[2], 16)}
    elif message[:3] in ("CTL", "SWL") and re.fullmatch(number, message[3:]):
        return {"center" if message.startswith("CTL") else "subwoofer": int(message[3:], 16)}
    return {}


def audio_level_command(key: str, level: int) -> str:
    """Set one NR575E audio parameter, without changing the other channels."""
    prefix, minimum, maximum, digits = {
        "bass": ("TFRB", -10, 10, 1),
        "treble": ("TFRT", -10, 10, 1),
        "center": ("CTL", -12, 12, 2),
        "subwoofer": ("SWL", -15, 12, 2),
    }[key]
    if type(level) is not int or not minimum <= level <= maximum:
        raise ValueError("Audio level is outside the receiver's range")
    value = "0" * (digits + 1) if level == 0 else ("+" if level > 0 else "-") + f"{abs(level):0{digits}X}"
    return prefix + value


class Session:
    """One background connection. Only status queries are sent automatically.

    Control commands are never replayed after a disconnect. The callback is called
    from this worker, so GUI clients should enqueue events onto their UI thread.
    """

    def __init__(self, host: str, port: int, emit: Callable[[str, str], None]) -> None:
        self.host, self.port, self.emit = host, port, emit
        self.ready = threading.Event()
        self.stopped = threading.Event()
        self.commands: queue.Queue[str] = queue.Queue(maxsize=24)
        self._query_lock = threading.Lock()
        self._queued_queries: set[str] = set()
        self.sock: socket.socket | None = None

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="Onkyo eISCP").start()

    def send(self, command: str) -> None:
        packet(command)  # Reject invalid input on the caller's thread.
        if not self.ready.is_set() or self.stopped.is_set():
            raise ConnectionError("Ресивер не подключён")
        with self._query_lock:
            if command.endswith("QSTN") and command in self._queued_queries:
                return
            try:
                self.commands.put_nowait(command)
            except queue.Full as exc:
                raise ConnectionError("Подождите завершения предыдущих команд") from exc
            if command.endswith("QSTN"):
                self._queued_queries.add(command)

    def stop(self) -> None:
        self.stopped.set()
        self.ready.clear()
        if self.sock:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self.sock.close()

    def _run(self) -> None:
        try:
            self.emit("connection", "connecting")
            with socket.create_connection((self.host, self.port), timeout=3.0) as sock:
                self.sock = sock
                if self.stopped.is_set():
                    return
                sock.settimeout(0.1)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                decoder = Decoder()
                # First verify that this is a responsive receiver, not just an open port.
                sock.sendall(packet("PWRQSTN"))
                connected_at = last_rx = time.monotonic()
                next_poll = connected_at + 8.0
                next_send = connected_at
                while not self.stopped.is_set():
                    now = time.monotonic()
                    if not self.ready.is_set() and now - connected_at > 5:
                        raise TimeoutError("Ресивер не ответил на запрос состояния")
                    if self.ready.is_set() and now - last_rx > 25:
                        raise TimeoutError("Ресивер перестал отвечать. Подключитесь повторно.")
                    if self.ready.is_set() and now >= next_send:
                        try:
                            command = self.commands.get_nowait()
                        except queue.Empty:
                            command = None
                        if command:
                            with self._query_lock:
                                self._queued_queries.discard(command)
                            sock.sendall(packet(command))
                            next_send = now + 0.10
                            self.emit("sent", command)
                        elif now >= next_poll:
                            for query in (*STATUS_COMMANDS, *AUDIO_STATUS_COMMANDS):
                                sock.sendall(packet(query))
                            next_poll = now + 8.0
                    try:
                        data = sock.recv(65536)
                    except socket.timeout:
                        continue
                    if not data:
                        raise ConnectionError("Ресивер закрыл соединение. Подключитесь повторно.")
                    for message in decoder.feed(data):
                        last_rx = time.monotonic()
                        if not self.ready.is_set() and message in ("PWR00", "PWR01"):
                            self.ready.set()
                            self.emit("connection", "connected")
                            for query in (*STATUS_COMMANDS[1:], "NRIQSTN", *AUDIO_STATUS_COMMANDS):
                                sock.sendall(packet(query))
                        self.emit("message", message)
        except (OSError, ValueError) as exc:
            if not self.stopped.is_set():
                self.emit("error", str(exc))
        finally:
            self.ready.clear()
            self.sock = None
            self.emit("connection", "disconnected")


def query_status(host: str, port: int = PORT, timeout: float = 4) -> dict[str, str]:
    """Read-only connection check, also useful from a terminal."""
    state = {}
    with socket.create_connection((host, port), timeout=3) as sock:
        sock.settimeout(0.2)
        for command in STATUS_COMMANDS:
            sock.sendall(packet(command))
        decoder = Decoder()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                data = sock.recv(65536)
            except socket.timeout:
                continue
            if not data:
                break
            for message in decoder.feed(data):
                if message[:3] in {command[:3] for command in STATUS_COMMANDS}:
                    state[message[:3]] = message[3:]
            if len(state) == len(STATUS_COMMANDS):
                break
    if state.get("PWR") not in ("00", "01"):
        raise TimeoutError("Нет ответа о питании ресивера")
    return state
