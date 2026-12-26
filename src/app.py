"""Window for converting GLB files into a 3ds Max 2023 scene."""

import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, ttk

from convert import convert_batch, load_settings, save_settings
from session_log import event, start_session
from smart_names import KEY_PLACEHOLDER, NOTE, key_is_stored, store_api_key


class App:
    def __init__(self):
        start_session()
        event("app", "start", {}, "window opening", None)
        self.settings = load_settings()
        self.files = []
        self.running = False
        self.alive = True
        self.proc_box = {"proc": None}
        self.messages = queue.Queue()
        self.last_open_dir = self.settings.get("open_folder") or ""
        self.drop_hwnd = None
        self.drop_error = None
        self.finished_dialog = None

        self.root = tk.Tk()
        self.root.title("GLB to Max")
        self.root.geometry("760x760")
        self.root.minsize(640, 480)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.output_var = tk.StringVar(value=self.settings.get("output_folder") or "")
        self.smart_var = tk.BooleanVar(value=bool(self.settings.get("smart_names")))
        self.model_var = tk.StringVar(value=self.settings.get("grok_model") or "")
        self.key_var = tk.StringVar(value=KEY_PLACEHOLDER if key_is_stored(self.settings) else "")
        self._build()
        self._enable_drop()
        self.log("Add GLB files, choose an output folder, then click Convert.")
        self.log("The zip has a MaxScript. Run that in 3ds Max 2023 and later. There is no FBX to import.")
        self.root.after(100, self.poll)

    def _build(self):
        style = ttk.Style()
        style.configure("TButton", font=("Segoe UI", 10), padding=6)
        style.configure("TLabel", font=("Segoe UI", 10))
        style.configure("Convert.TButton", font=("Segoe UI", 11), padding=8)

        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)
        outer.rowconfigure(6, weight=1)

        ttk.Label(outer, text="Drop GLB files onto this window, or use Add GLB.").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 6)
        )

        list_frame = ttk.Frame(outer)
        list_frame.grid(row=1, column=0, columnspan=2, sticky="nsew")
        list_frame.rowconfigure(0, weight=1)
        list_frame.columnconfigure(0, weight=1)
        self.listbox = tk.Listbox(
            list_frame,
            selectmode=tk.EXTENDED,
            font=("Segoe UI", 10),
            activestyle="dotbox",
        )
        y_scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.listbox.yview)
        x_scroll = ttk.Scrollbar(list_frame, orient="horizontal", command=self.listbox.xview)
        self.listbox.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        self.listbox.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")

        buttons = ttk.Frame(outer)
        buttons.grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 8))
        self.add_button = ttk.Button(buttons, text="Add GLB", command=self.add_glb)
        self.remove_button = ttk.Button(buttons, text="Remove", command=self.remove_selected)
        self.clear_button = ttk.Button(buttons, text="Clear", command=self.clear_files)
        self.add_button.pack(side="left", padx=(0, 6))
        self.remove_button.pack(side="left", padx=(0, 6))
        self.clear_button.pack(side="left")

        folder = ttk.Frame(outer)
        folder.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        folder.columnconfigure(1, weight=1)
        ttk.Label(folder, text="Output folder").grid(row=0, column=0, padx=(0, 8))
        self.folder_entry = ttk.Entry(folder, textvariable=self.output_var)
        self.folder_entry.grid(row=0, column=1, sticky="ew")
        self.browse_button = ttk.Button(folder, text="Browse", command=self.browse_folder)
        self.browse_button.grid(row=0, column=2, padx=(8, 0))

        settings = ttk.LabelFrame(outer, text="Settings", padding=8)
        settings.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        settings.columnconfigure(1, weight=1)
        self.smart_check = ttk.Checkbutton(
            settings,
            text="Smart names (Grok)",
            variable=self.smart_var,
            command=self._save_smart_settings,
        )
        self.smart_check.grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(settings, text="xAI API key").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=(6, 0))
        self.key_entry = ttk.Entry(settings, textvariable=self.key_var, show="*")
        self.key_entry.grid(row=1, column=1, sticky="ew", pady=(6, 0))
        self.key_entry.bind("<FocusIn>", self._clear_key_placeholder)
        self.key_entry.bind("<KeyPress>", self._clear_key_placeholder)
        self.key_entry.bind("<FocusOut>", self._store_typed_key)
        ttk.Label(settings, text="Grok model").grid(row=2, column=0, sticky="w", padx=(0, 8), pady=(6, 0))
        self.model_entry = ttk.Entry(settings, textvariable=self.model_var)
        self.model_entry.grid(row=2, column=1, sticky="ew", pady=(6, 0))
        self.model_entry.bind("<FocusOut>", lambda _event: self._save_smart_settings())
        ttk.Label(settings, text="Leave empty to use xAI's default Grok model").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(2, 0)
        )
        ttk.Label(settings, text=NOTE, wraplength=700).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(6, 0)
        )

        self.convert_button = ttk.Button(
            outer, text="Convert", style="Convert.TButton", command=self.convert
        )
        self.convert_button.grid(row=5, column=0, columnspan=2, sticky="w", pady=(0, 8))

        ttk.Label(outer, text="Log").grid(row=6, column=0, sticky="nw")
        log_frame = ttk.Frame(outer)
        log_frame.grid(row=6, column=0, columnspan=2, sticky="nsew", pady=(22, 0))
        log_frame.rowconfigure(0, weight=1)
        log_frame.columnconfigure(0, weight=1)
        self.log_box = tk.Text(log_frame, height=12, font=("Consolas", 10), wrap="word")
        log_scroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_box.yview)
        self.log_box.configure(yscrollcommand=log_scroll.set)
        self.log_box.grid(row=0, column=0, sticky="nsew")
        log_scroll.grid(row=0, column=1, sticky="ns")

    def add_glb(self):
        initial = self.last_open_dir if self.last_open_dir and os.path.isdir(self.last_open_dir) else None
        paths = filedialog.askopenfilenames(
            title="Add GLB",
            filetypes=[("glTF Binary", "*.glb")],
            initialdir=initial,
        )
        if paths:
            self.add_paths(paths)

    def add_paths(self, paths):
        added = False
        for path in paths:
            if os.path.isdir(path):
                self.log(f"Skipped (not a GLB file): {path}")
                continue
            if os.path.splitext(path)[1].lower() != ".glb":
                self.log(f"Skipped (not a GLB file): {os.path.basename(path)}")
                continue
            if not os.path.isfile(path):
                self.log(f"Could not find {path}")
                continue
            key = os.path.normcase(os.path.normpath(path))
            if any(os.path.normcase(os.path.normpath(existing)) == key for existing in self.files):
                self.log(f"Already in the list: {os.path.basename(path)}")
                continue
            self.files.append(os.path.abspath(path))
            added = True
        if added:
            self.last_open_dir = os.path.dirname(self.files[-1])
            self.settings["open_folder"] = self.last_open_dir
            save_settings(self.settings)
            self.refresh_list()

    def remove_selected(self):
        selected = list(self.listbox.curselection())
        if not selected:
            self.log("Select a file in the list, then click Remove.")
            return
        for index in reversed(selected):
            del self.files[index]
        self.refresh_list()

    def clear_files(self):
        self.files.clear()
        self.refresh_list()

    def refresh_list(self):
        self.listbox.delete(0, "end")
        for path in self.files:
            self.listbox.insert("end", self._label(path))

    def _label(self, path):
        base = os.path.basename(path)
        same = [
            other for other in self.files
            if os.path.basename(other).lower() == base.lower()
        ]
        if len(same) > 1:
            return os.path.join(os.path.basename(os.path.dirname(path)), base)
        return base

    def browse_folder(self):
        current = self.output_var.get().strip()
        initial = current if current and os.path.isdir(current) else None
        folder = filedialog.askdirectory(title="Output folder", initialdir=initial)
        if not folder:
            return
        self.output_var.set(folder)
        self.settings["output_folder"] = folder
        save_settings(self.settings)

    def convert(self):
        if self.running:
            return
        files = list(self.files)
        output = self.output_var.get().strip()
        self.settings["output_folder"] = output
        if self.last_open_dir:
            self.settings["open_folder"] = self.last_open_dir
        self._store_typed_key()
        self._save_smart_settings()
        options = {
            "smart_names": bool(self.smart_var.get()),
            "grok_model": self.model_var.get().strip(),
        }
        self.running = True
        self._set_busy(True)
        event("app", "convert", {"files": [os.path.basename(path) for path in files], "count": len(files)}, "started", None)
        worker = threading.Thread(target=self._run_convert, args=(files, output, options), daemon=True)
        worker.start()

    def _save_smart_settings(self):
        self.settings["smart_names"] = bool(self.smart_var.get())
        self.settings["grok_model"] = self.model_var.get().strip()
        save_settings(self.settings)

    def _clear_key_placeholder(self, _event=None):
        if self.key_var.get() == KEY_PLACEHOLDER:
            self.key_var.set("")

    def _store_typed_key(self, _event=None):
        typed = self.key_var.get()
        if not typed or typed == KEY_PLACEHOLDER or KEY_PLACEHOLDER in typed:
            if key_is_stored(self.settings):
                self.key_var.set(KEY_PLACEHOLDER)
            elif typed:
                self.key_var.set("")
            return
        try:
            stored = store_api_key(typed)
        except Exception:
            self.log("Could not store the xAI API key in Windows Credential Manager.")
            return
        if not stored:
            return
        self.settings["xai_key_present"] = True
        save_settings(self.settings)
        self.key_var.set(KEY_PLACEHOLDER)

    def _run_convert(self, files, output, options=None):
        result = (0, 1)
        try:
            result = convert_batch(files, output, self.log_later, self.proc_box, options)
        except Exception as exc:
            event("app", "convert", {"count": len(files)}, "failed", exc)
            self.log_later(f"Error: {exc}")
        finally:
            event("app", "convert", {"count": len(files)}, {"succeeded": result[0], "failed": result[1]}, None)
            self.messages.put(("done", result))

    def _set_busy(self, busy):
        state = "disabled" if busy else "normal"
        self.convert_button.configure(state=state)
        self.add_button.configure(state=state)
        self.remove_button.configure(state=state)
        self.clear_button.configure(state=state)
        self.browse_button.configure(state=state)
        self.folder_entry.configure(state=state)
        self.smart_check.configure(state=state)
        self.key_entry.configure(state=state)
        self.model_entry.configure(state=state)

    def log_later(self, message):
        self.messages.put(("log", message))

    def log(self, message):
        self.log_box.insert("end", message + "\n")
        self.log_box.see("end")

    def poll(self):
        if not self.alive:
            return
        try:
            while True:
                kind, payload = self.messages.get_nowait()
                if kind == "log":
                    self.log(payload)
                elif kind == "drop":
                    self.add_paths(payload)
                elif kind == "done":
                    self.running = False
                    self._set_busy(False)
                    self._show_finished(payload)
        except queue.Empty:
            pass
        except tk.TclError:
            return
        if self.alive:
            self.root.after(100, self.poll)

    def _show_finished(self, result):
        self._close_finished()
        dialog = tk.Toplevel(self.root)
        dialog.title("Finished")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.attributes("-topmost", True)
        frame = ttk.Frame(dialog, padding=20)
        frame.pack()
        label = ttk.Label(frame, text=self._finished_message(result), font=("Segoe UI", 12))
        label.pack(pady=(0, 16))
        button = ttk.Button(frame, text="OK", command=self._close_finished)
        button.pack()
        dialog.protocol("WM_DELETE_WINDOW", self._close_finished)
        dialog.update_idletasks()
        width = dialog.winfo_width()
        height = dialog.winfo_height()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - width) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - height) // 2)
        dialog.geometry(f"+{x}+{y}")
        dialog.grab_set()
        button.focus_set()
        self.finished_dialog = dialog
        self.finished_label = label
        self.finished_button = button

    def _finished_message(self, result):
        if not isinstance(result, tuple) or len(result) != 2:
            return "Finished."
        succeeded, failed = result
        if succeeded and not failed:
            return "Finished."
        if succeeded and failed:
            return "Finished. Some files had a problem. Check the log."
        return "Finished. Nothing was converted. Check the log."

    def _close_finished(self):
        dialog = self.finished_dialog
        self.finished_dialog = None
        if dialog is None:
            return
        try:
            dialog.grab_release()
        except tk.TclError:
            pass
        try:
            dialog.destroy()
        except tk.TclError:
            pass

    def on_close(self):
        event("app", "close", {}, "closing", None)
        self._close_finished()
        self.alive = False
        proc = self.proc_box.get("proc")
        if proc is not None and proc.poll() is None:
            proc.kill()
        self.root.destroy()

    def _enable_drop(self):
        if sys.platform != "win32":
            return
        try:
            self.drop_hwnd = _hook_file_drop(self.root, self.messages)
        except Exception as exc:
            self.drop_error = exc
            self.drop_hwnd = None


def _hook_file_drop(root, messages):
    import ctypes
    from ctypes import wintypes

    WM_DROPFILES = 0x0233
    GWLP_WNDPROC = -4
    GWL_EXSTYLE = -20
    WS_EX_ACCEPTFILES = 0x00000010

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    set_style = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t)(
        ("SetWindowLongPtrW", user32)
    )
    set_proc = ctypes.WINFUNCTYPE(ctypes.c_void_p, wintypes.HWND, ctypes.c_int, ctypes.c_void_p)(
        ("SetWindowLongPtrW", user32)
    )
    get_style = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, ctypes.c_int)(
        ("GetWindowLongPtrW", user32)
    )

    user32.GetParent.argtypes = [wintypes.HWND]
    user32.GetParent.restype = wintypes.HWND
    user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.CallWindowProcW.restype = LRESULT
    enum_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumChildWindows.argtypes = [wintypes.HWND, enum_type, wintypes.LPARAM]
    user32.EnumChildWindows.restype = wintypes.BOOL
    shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
    shell32.DragFinish.argtypes = [wintypes.HANDLE]
    # A plain text pointer is the wrong place to write a path. Windows then
    # writes past the end of a temporary buffer and the window dies.
    shell32.DragQueryFileW.argtypes = [
        wintypes.HANDLE,
        wintypes.UINT,
        ctypes.POINTER(ctypes.c_wchar),
        wintypes.UINT,
    ]
    shell32.DragQueryFileW.restype = wintypes.UINT

    def as_hwnd(value):
        if isinstance(value, int):
            return value
        raw = getattr(value, "value", None)
        if isinstance(raw, bytes):
            return int.from_bytes(raw, "little")
        if raw is None:
            return 0
        return int(raw)

    root.update_idletasks()
    child = root.winfo_id()
    parent = as_hwnd(user32.GetParent(child))
    top = parent or child
    previous = {}

    def read_drop(handle):
        count = shell32.DragQueryFileW(handle, 0xFFFFFFFF, None, 0)
        if count > 4096:
            return []
        files = []
        for index in range(count):
            length = shell32.DragQueryFileW(handle, index, None, 0)
            if length <= 0 or length > 32768:
                continue
            buf = ctypes.create_unicode_buffer(length + 1)
            shell32.DragQueryFileW(handle, index, buf, length + 1)
            if buf.value:
                files.append(buf.value)
        return files

    def wndproc(handle, msg, wparam, lparam):
        if msg == WM_DROPFILES:
            # Do not touch the window from here. Windows is still inside the
            # drop, and talking to Tk at that moment closes the app.
            try:
                files = read_drop(wparam)
                if files:
                    messages.put(("drop", files))
            except Exception:
                pass
            try:
                shell32.DragFinish(wparam)
            except Exception:
                pass
            return 0
        proc = previous.get(as_hwnd(handle))
        if not proc:
            return 0
        return user32.CallWindowProcW(proc, handle, msg, wparam, lparam)

    callback = WNDPROC(wndproc)
    root._drop_callback = callback

    def accept(hwnd):
        key = as_hwnd(hwnd)
        if key in previous or key == 0:
            return
        style = get_style(hwnd, GWL_EXSTYLE)
        set_style(hwnd, GWL_EXSTYLE, style | WS_EX_ACCEPTFILES)
        proc = set_proc(hwnd, GWLP_WNDPROC, ctypes.cast(callback, ctypes.c_void_p))
        if proc:
            previous[key] = proc
            shell32.DragAcceptFiles(hwnd, True)

    accept(top)
    if child != top:
        accept(child)

    enum_proc = enum_type(lambda hwnd, _lparam: (accept(hwnd), True)[1])
    root._drop_enum = enum_proc
    user32.EnumChildWindows(top, enum_proc, 0)
    return as_hwnd(top)


def main():
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
    App().root.mainloop()


if __name__ == "__main__":
    main()
