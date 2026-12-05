"""Personal Cam's Windows controls."""
import asyncio
import logging
import os
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import win32api
import win32event
import winerror

from personal_cam.firewall import configure
from personal_cam.host import Host
from personal_cam.security import Vault, iphone_profile

DATA = Path(os.environ["LOCALAPPDATA"]) / "PersonalCam"


class Desktop:
    def __init__(self, root, loop, host):
        self.root, self.loop, self.host = root, loop, host
        self.closing = False
        self.phone = None
        self.settings_dialog = None
        root.title("Personal Cam")
        root.minsize(440, 225)
        root.protocol("WM_DELETE_WINDOW", self.close)
        style = ttk.Style()
        style.configure("Title.TLabel", font=("Segoe UI", 23, "bold"))
        style.configure("Status.TLabel", font=("Segoe UI Semibold", 14))
        style.configure("Detail.TLabel", font=("Segoe UI", 10))
        style.configure("TButton", padding=(12, 7))

        body = ttk.Frame(root, padding=22)
        body.pack(fill=tk.BOTH, expand=True)
        ttk.Label(body, text="Personal Cam", style="Title.TLabel").pack(anchor=tk.W)
        self.status = ttk.Label(body, text="Stopped", style="Status.TLabel")
        self.status.pack(anchor=tk.W, pady=(12, 0))
        self.detail = ttk.Label(body, wraplength=395, style="Detail.TLabel")
        self.detail.pack(anchor=tk.W, fill=tk.X)
        actions = ttk.Frame(body)
        actions.pack(fill=tk.X, pady=(18, 10))
        self.start = ttk.Button(actions, text="Start", command=lambda: self.submit(host.start()))
        self.start.pack(side=tk.LEFT, padx=(0, 8))
        self.stop = ttk.Button(actions, text="Stop", command=lambda: self.submit(host.stop()))
        self.stop.pack(side=tk.LEFT)
        ttk.Separator(body).pack(fill=tk.X, pady=4)
        tools = ttk.Frame(body)
        tools.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(tools, text="Phone setup", command=self.open_phone).pack(side=tk.LEFT, padx=(0, 8))
        self.settings_button = ttk.Button(tools, text="Settings", command=self.open_settings)
        self.settings_button.pack(side=tk.LEFT)
        self.submit(host.launch())
        self.poll()

    def submit(self, operation, callback=None, *, silent=False):
        future = asyncio.run_coroutine_threadsafe(operation, self.loop)

        def finished():
            if not future.done():
                if not self.closing or callback:
                    self.root.after(45, finished)
                return
            try:
                result = future.result()
            except Exception as error:
                if not silent and not self.closing:
                    detail = str(error) if isinstance(error, ValueError) else "Close Personal Cam and try again."
                    messagebox.showerror("Personal Cam", detail, parent=self.root)
                if callback and self.closing:
                    self.root.destroy()
            else:
                if callback:
                    callback(result)

        self.root.after(0, finished)

    def poll(self):
        async def snapshot():
            return self.host.snapshot()

        def render(state):
            if self.closing:
                return
            self.status.config(text=state.status)
            self.detail.config(text=state.detail)
            self.start.state(["!disabled"] if state.origin and state.status in ("Stopped", "Error") else ["disabled"])
            self.stop.state(["!disabled"] if state.status in ("Starting", "Ready", "Phone connected") else ["disabled"])
            self.settings_button.state(["!disabled"] if state.status in ("Stopped", "Error") else ["disabled"])
            if self.phone and self.phone.winfo_exists():
                self.render_phone(state)
            self.root.after(300, self.poll)

        self.submit(snapshot(), render, silent=True)

    def open_phone(self):
        if self.phone and self.phone.winfo_exists():
            self.phone.lift()
            return
        win = tk.Toplevel(self.root)
        self.phone = win
        win.title("Personal Cam · Phone setup")
        win.transient(self.root)
        body = ttk.Frame(win, padding=18)
        body.pack(fill=tk.BOTH, expand=True)
        ttk.Label(body, text="Phone setup", style="Status.TLabel").pack(anchor=tk.W)
        ttk.Label(
            body, text=(
                "1. Allow the scoped Windows Firewall rules for this home network.\n"
                "2. Export the iPhone trust profile. Move it directly to the iPhone with a USB drive "
                "or an authenticated file transfer. Open it, install it in Settings, then enable full trust in "
                "General → About → Certificate Trust Settings.\n"
                "3. Open the address below in Safari. Use Share → Add to Home Screen, "
                "open the icon, then start pairing here."
            ), wraplength=435, justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(8, 10))
        self.origin = tk.StringVar(win)
        ttk.Entry(body, textvariable=self.origin, width=49, state="readonly").pack(fill=tk.X)
        self.fp = ttk.Label(body, wraplength=435, justify=tk.LEFT)
        self.fp.pack(anchor=tk.W, pady=8)
        setup = ttk.Frame(body)
        setup.pack(anchor=tk.W, pady=4)
        self.export = ttk.Button(setup, text="Export iPhone trust profile", command=self.export_ca)
        self.export.pack(side=tk.LEFT, padx=(0, 8))
        self.firewall = ttk.Button(setup, text="Configure firewall", command=self.configure_firewall)
        self.firewall.pack(side=tk.LEFT)
        self.pair_status = ttk.Label(body, wraplength=435, style="Status.TLabel")
        self.pair_status.pack(anchor=tk.W, pady=(14, 4))
        actions = ttk.Frame(body)
        actions.pack(anchor=tk.W)
        self.pair_open = ttk.Button(actions, text="Start pairing", command=lambda: self.pair("open"))
        self.pair_open.pack(side=tk.LEFT)
        self.pair_approve = ttk.Button(actions, text="Approve phone", command=lambda: self.pair("approve"))
        self.pair_approve.pack(side=tk.LEFT, padx=6)
        self.pair_cancel = ttk.Button(actions, text="Cancel", command=lambda: self.pair("cancel"))
        self.pair_cancel.pack(side=tk.LEFT)
        self.pair_revoke = ttk.Button(actions, text="Remove paired phone", command=self.revoke)
        self.pair_revoke.pack(side=tk.LEFT, padx=6)

    def render_phone(self, state):
        address = state.origin or "Waiting for a Private home network"
        if self.origin.get() != address:
            self.origin.set(address)
        self.fp.config(text=("CA SHA-256 fingerprint\n" + state.fingerprint) if state.fingerprint else "")
        for button, active in (
            (self.export, state.origin), (self.firewall, state.origin),
            (self.pair_open, state.origin and not state.paired and not state.pairing),
            (self.pair_approve, state.pending), (self.pair_cancel, state.pairing),
            (self.pair_revoke, state.paired),
        ):
            button.state(["!disabled"] if active else ["disabled"])
        if state.pending:
            text = "Confirm the request from the phone in your hand."
        elif state.code:
            text = "Enter this code on the phone   " + state.code
        elif state.pairing:
            text = "Waiting for the phone to finish."
        elif state.paired:
            text = "One phone is paired."
        else:
            text = "Pairing is closed."
        self.pair_status.config(text=text)

    def pair(self, action):
        self.submit(self.host.pair_action(action))

    def revoke(self):
        if messagebox.askyesno("Remove paired phone", "End its live connection and remove its access?", parent=self.phone):
            self.pair("revoke")

    def configure_firewall(self):
        async def run():
            if self.host.lan:
                await configure(self.host.lan)

        self.submit(run, lambda _: messagebox.showinfo(
            "Personal Cam", "The Private home-network firewall rules are ready.", parent=self.root,
        ))

    def export_ca(self):
        def write(certificate):
            if not certificate:
                return
            destination = filedialog.asksaveasfilename(
                parent=self.phone, defaultextension=".mobileconfig", initialfile="Personal-Cam.mobileconfig",
                filetypes=[("iPhone trust profile", "*.mobileconfig"), ("Public CA certificate", "*.cer")],
            )
            if destination:
                try:
                    path = Path(destination)
                    path.write_bytes(certificate if path.suffix.lower() == ".cer" else iphone_profile(certificate))
                except OSError:
                    messagebox.showerror("Personal Cam", "Could not save that certificate file.", parent=self.phone)

        self.submit(self.host.certificate(), write)

    def open_settings(self):
        if self.settings_dialog and self.settings_dialog.winfo_exists():
            self.settings_dialog.lift()
            return
        self.settings_dialog = tk.Toplevel(self.root)
        dialog = self.settings_dialog
        dialog.title("Personal Cam · Settings")
        dialog.transient(self.root)
        body = ttk.Frame(dialog, padding=18)
        body.pack(fill=tk.BOTH, expand=True)
        ttk.Label(body, text="Looking for devices and Private networks…").pack(anchor=tk.W)
        self.submit(self.host.settings(), lambda result: self.render_settings(dialog, body, result))

    def render_settings(self, dialog, body, result):
        if not dialog.winfo_exists():
            return
        for widget in body.winfo_children():
            widget.destroy()
        networks, devices, selected, interface = result
        choices = [
            ("Camera", devices["video"], selected.get("video")),
            ("Microphone", devices["audio"], selected.get("audio")),
        ]
        if len(networks) > 1 or (networks and interface and networks[0].index != interface):
            choices.append(("Private home network", [(net.index, net.name) for net in networks], interface))
        selectors = []
        for label, entries, previous in choices:
            options = [(None, "Automatic")] + entries
            ids = [item[0] for item in options]
            ttk.Label(body, text=label).pack(anchor=tk.W, pady=(8, 2))
            combo = ttk.Combobox(body, state="readonly", values=[item[1] for item in options], width=48)
            combo.current(ids.index(previous) if previous in ids else 0)
            combo.pack(fill=tk.X)
            selectors.append((combo, ids))
        if not devices["video"] or not devices["audio"]:
            ttk.Label(body, text="Windows could not list both a camera and a microphone.").pack(anchor=tk.W, pady=8)

        def save():
            camera, mic, *selection = (ids[combo.current()] for combo, ids in selectors)
            index = selection[0] if selection else interface
            self.submit(self.host.save_settings(index, camera, mic), lambda _: dialog.destroy())

        ttk.Button(body, text="Save", command=save).pack(anchor=tk.W, pady=(12, 0))

    def close(self):
        if self.closing:
            return
        self.closing = True
        self.status.config(text="Stopping")
        self.start.state(["disabled"])
        self.stop.state(["disabled"])
        self.submit(self.host.close(), lambda _: self.root.destroy())


def main():
    logging.disable(logging.CRITICAL)
    mutex = win32event.CreateMutex(None, False, "Local\\PersonalCamDesktop")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo("Personal Cam", "Personal Cam is already open.")
        root.destroy()
        mutex.Close()
        return
    root = tk.Tk()
    loop = asyncio.new_event_loop()
    try:
        host = Host(Vault(DATA))
        worker = threading.Thread(target=loop.run_forever, name="Personal Cam host", daemon=True)
        worker.start()
        Desktop(root, loop, host)
        root.mainloop()
        loop.call_soon_threadsafe(loop.stop)
        worker.join(timeout=2)
    except Exception:
        messagebox.showerror("Personal Cam", "Personal Cam could not open. Check access to your local app data.")
    finally:
        mutex.Close()


if __name__ == "__main__":
    main()
