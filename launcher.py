#!/usr/bin/env python3
"""
reTHAWed Mod Launcher — Cyberpunk Edition
Mod manager for Tony Hawk's American Wasteland (reTHAWed)
"""

import os
import sys
import json
import shutil
import zipfile
import subprocess
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import threading

# ─── CONFIG ──────────────────────────────────────────────────────────────────
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rethawed_launcher_config.json")

DEFAULT_CONFIG = {
    "usermods_path": r"D:\games\twah\Game\data\mod\UserMods",
    "exe_path": "",
    "window_width": 1100,
    "window_height": 750,
}

MOD_CATEGORIES = [
    "CAS", "DeckGraphics", "DeckPly", "DeckStains", "DeckStickers",
    "Eyes", "GripGraphics", "Logos", "Maps", "MusicPacks",
    "Skaters", "SleeveTattoos", "Stickers", "Tags",
    "TruckStickers", "VoicePacks", "WheelGraphics"
]

DISABLED_SUFFIX = "__DISABLED"

# ─── CYBERPUNK COLORS ────────────────────────────────────────────────────────
class Colors:
    BG_DARK      = "#0a0a0f"
    BG_PANEL     = "#12121a"
    BG_CARD      = "#1a1a2e"
    BG_INPUT     = "#16162a"
    BG_HOVER     = "#22223a"
    BG_SELECTED  = "#2a1a3e"
    NEON_CYAN    = "#00f0ff"
    NEON_PINK    = "#ff2a6d"
    NEON_PURPLE  = "#b026ff"
    NEON_GREEN   = "#05ffa1"
    NEON_YELLOW  = "#f0e030"
    TEXT_PRIMARY  = "#e0e0f0"
    TEXT_SECONDARY= "#8888aa"
    TEXT_DIM     = "#555570"
    BORDER       = "#2a2a40"
    BORDER_GLOW  = "#00f0ff"
    DANGER       = "#ff2a6d"
    SUCCESS      = "#05ffa1"
    WARNING      = "#f0e030"


# ─── CONFIG MANAGEMENT ───────────────────────────────────────────────────────
def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            cfg = DEFAULT_CONFIG.copy()
            cfg.update(saved)
            return cfg
        except Exception:
            pass
    return DEFAULT_CONFIG.copy()


def save_config(cfg):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Config save error: {e}")


# ─── MOD SCANNER ─────────────────────────────────────────────────────────────
class ModInfo:
    """Represents a single mod (a folder inside a category)."""
    def __init__(self, name, category, path, enabled):
        self.name = name
        self.category = category
        self.path = path
        self.enabled = enabled
        self._file_count = None
        self._size = None

    @property
    def file_count(self):
        if self._file_count is None:
            self._calc_stats()
        return self._file_count

    @property
    def size_bytes(self):
        if self._size is None:
            self._calc_stats()
        return self._size

    @property
    def size_display(self):
        b = self.size_bytes
        if b < 1024:
            return f"{b} B"
        elif b < 1024 * 1024:
            return f"{b / 1024:.1f} KB"
        elif b < 1024 * 1024 * 1024:
            return f"{b / (1024*1024):.1f} MB"
        else:
            return f"{b / (1024*1024*1024):.2f} GB"

    def _calc_stats(self):
        count = 0
        total = 0
        try:
            for root, dirs, files in os.walk(self.path):
                count += len(files)
                for f in files:
                    try:
                        total += os.path.getsize(os.path.join(root, f))
                    except OSError:
                        pass
        except OSError:
            pass
        self._file_count = count
        self._size = total

    @property
    def real_category(self):
        """Category name without disabled suffix."""
        return self.category.replace(DISABLED_SUFFIX, "")


def scan_mods(usermods_path):
    """Scan the UserMods directory and return a list of ModInfo objects."""
    mods = []
    if not os.path.isdir(usermods_path):
        return mods

    for entry in os.listdir(usermods_path):
        cat_path = os.path.join(usermods_path, entry)
        if not os.path.isdir(cat_path):
            continue

        # Check if this is a known category or a disabled version
        is_disabled_cat = entry.endswith(DISABLED_SUFFIX)
        base_cat = entry[:-len(DISABLED_SUFFIX)] if is_disabled_cat else entry

        if base_cat not in MOD_CATEGORIES:
            continue

        # Each subfolder inside the category is a mod
        for mod_entry in os.listdir(cat_path):
            mod_path = os.path.join(cat_path, mod_entry)
            if os.path.isdir(mod_path):
                enabled = not is_disabled_cat
                mods.append(ModInfo(
                    name=mod_entry,
                    category=base_cat,
                    path=mod_path,
                    enabled=enabled
                ))
            # Also handle single-file mods (loose files in category folder)
            elif os.path.isfile(mod_path):
                enabled = not is_disabled_cat
                mods.append(ModInfo(
                    name=mod_entry,
                    category=base_cat,
                    path=mod_path,
                    enabled=enabled
                ))

    mods.sort(key=lambda m: (m.category, m.name.lower()))
    return mods


def toggle_mod(mod, usermods_path):
    """Enable or disable a mod by moving it between category and category__DISABLED."""
    if mod.enabled:
        # Disable: move from category/ to category__DISABLED/
        dest_dir = os.path.join(usermods_path, mod.category + DISABLED_SUFFIX)
    else:
        # Enable: move from category__DISABLED/ to category/
        dest_dir = os.path.join(usermods_path, mod.category)

    os.makedirs(dest_dir, exist_ok=True)
    dest_path = os.path.join(dest_dir, mod.name)

    if os.path.exists(dest_path):
        messagebox.showerror("Fehler", f"'{mod.name}' existiert bereits im Zielordner.")
        return False

    try:
        shutil.move(mod.path, dest_path)
        mod.path = dest_path
        mod.enabled = not mod.enabled
        return True
    except Exception as e:
        messagebox.showerror("Fehler", f"Konnte Mod nicht verschieben:\n{e}")
        return False


def _normalize_zip_paths(names_raw):
    """Normalize ZIP entry paths: replace backslashes with forward slashes.
    
    Windows-created ZIPs often use backslashes, which breaks path splitting.
    Returns list of normalized path strings.
    """
    return [n.replace("\\", "/") for n in names_raw]


def _split_zip_path(path):
    """Split a ZIP path into parts, handling both / and \\ separators."""
    return path.replace("\\", "/").strip("/").split("/")


def detect_mod_category(zip_path):
    """Try to detect the mod category from ZIP contents.
    
    Returns:
        - "__MODPACK__" if the ZIP contains multiple category folders (a mod pack)
        - A category name string if a single category is detected
        - None if detection fails
    """
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            names_raw = zf.namelist()
            # Normalize all paths (fix Windows backslash ZIPs)
            names_norm = _normalize_zip_paths(names_raw)
            names = [n.lower() for n in names_norm]

            # ── First: Check if this is a mod pack with category folders ─────
            # Get top-level folders in the ZIP
            top_entries = set()
            for n in names_norm:
                parts = n.strip("/").split("/")
                if parts[0]:
                    top_entries.add(parts[0])

            # Check if top-level folders ARE category names (direct pack)
            top_cats = [e for e in top_entries if e in MOD_CATEGORIES]
            if len(top_cats) >= 2:
                return "__MODPACK__"

            # Check if there's a single root folder containing category folders
            # e.g. "Team Spica (Umamusume)/UserMods/Skaters/..."
            if len(top_entries) == 1:
                root = list(top_entries)[0]
                second_level = set()
                for n in names_norm:
                    parts = n.strip("/").split("/")
                    if len(parts) >= 2 and parts[0] == root:
                        second_level.add(parts[1])
                # Check second level
                second_cats = [e for e in second_level if e in MOD_CATEGORIES]
                if len(second_cats) >= 2:
                    return "__MODPACK__"
                # Check if there's a "UserMods" folder in between
                if "UserMods" in second_level:
                    third_level = set()
                    for n in names_norm:
                        parts = n.strip("/").split("/")
                        if len(parts) >= 3 and parts[0] == root and parts[1] == "UserMods":
                            third_level.add(parts[2])
                    third_cats = [e for e in third_level if e in MOD_CATEGORIES]
                    if len(third_cats) >= 2:
                        return "__MODPACK__"

            # ── Single-category detection ────────────────────────────────────
            # Check for map indicators
            for n in names:
                if "level" in n and (".qb" in n or ".pre" in n or ".col" in n):
                    return "Maps"

            # Check for skater indicators
            for n in names:
                if "mdl" in n or "skater" in n.lower():
                    return "Skaters"

            # Check for music
            for n in names:
                if n.endswith((".mp3", ".ogg", ".wav", ".wma")):
                    return "MusicPacks"

            # Check for cas / create-a-skater
            for n in names:
                if "cas" in n.lower():
                    return "CAS"

            # Check for image-heavy content (graphics mods)
            img_ext = (".png", ".jpg", ".jpeg", ".bmp", ".tga", ".dds")
            img_count = sum(1 for n in names if any(n.endswith(e) for e in img_ext))
            if img_count > 0:
                # Try to guess from folder structure
                for n in names:
                    nl = n.lower()
                    for cat in MOD_CATEGORIES:
                        if cat.lower() in nl:
                            return cat

    except Exception:
        pass
    return None


def _extract_zip_normalized(zf, dest_dir):
    """Extract a ZIP file with normalized paths (backslashes → forward slashes).
    
    Python's zipfile.extractall() does NOT create proper folder structures
    when ZIP entries use backslashes (common in Windows-created ZIPs).
    This function handles that correctly.
    """
    for info in zf.infolist():
        # Normalize the path
        norm_path = info.filename.replace("\\", "/")
        # Skip directory entries
        if norm_path.endswith("/"):
            continue
        # Build the full destination path
        dest_path = os.path.join(dest_dir, *norm_path.split("/"))
        # Create parent directories
        os.makedirs(os.path.dirname(dest_path), exist_ok=True)
        # Extract file
        with zf.open(info) as src, open(dest_path, "wb") as dst:
            shutil.copyfileobj(src, dst)


def install_modpack_from_zip(zip_path, usermods_path):
    """Install a mod pack ZIP that contains multiple category folders.
    
    Handles these structures (with both / and \\ separators):
      - ZIP/Skaters/...  ZIP/DeckGraphics/...  (categories at top level)
      - ZIP/PackName/Skaters/...               (categories under a root folder)
      - ZIP/PackName/UserMods/Skaters/...      (categories under root/UserMods)
    
    Returns: list of (mod_name, category) tuples for successfully installed mods.
    """
    installed = []
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            names_raw = zf.namelist()
            names_norm = _normalize_zip_paths(names_raw)

            # Determine the prefix path to the category folders
            top_entries = set()
            for n in names_norm:
                parts = n.strip("/").split("/")
                if parts[0]:
                    top_entries.add(parts[0])

            prefix = ""
            top_cats = [e for e in top_entries if e in MOD_CATEGORIES]

            if len(top_cats) >= 2:
                # Categories at top level
                prefix = ""
            elif len(top_entries) == 1:
                root = list(top_entries)[0]
                # Check root/Category
                second_level = set()
                for n in names_norm:
                    parts = n.strip("/").split("/")
                    if len(parts) >= 2 and parts[0] == root:
                        second_level.add(parts[1])

                second_cats = [e for e in second_level if e in MOD_CATEGORIES]
                if len(second_cats) >= 2:
                    prefix = root + "/"
                elif "UserMods" in second_level:
                    # Check root/UserMods/Category
                    third_level = set()
                    for n in names_norm:
                        parts = n.strip("/").split("/")
                        if len(parts) >= 3 and parts[0] == root and parts[1] == "UserMods":
                            third_level.add(parts[2])
                    third_cats = [e for e in third_level if e in MOD_CATEGORIES]
                    if len(third_cats) >= 2:
                        prefix = root + "/UserMods/"

            # Extract to temp dir with normalized paths, then copy
            import tempfile
            with tempfile.TemporaryDirectory() as tmp_dir:
                _extract_zip_normalized(zf, tmp_dir)

                # Find the actual base directory containing category folders
                base_dir = tmp_dir
                if prefix:
                    for part in prefix.strip("/").split("/"):
                        candidate = os.path.join(base_dir, part)
                        if os.path.isdir(candidate):
                            base_dir = candidate
                        else:
                            # Try to find it case-insensitively
                            found = False
                            if os.path.isdir(base_dir):
                                for entry in os.listdir(base_dir):
                                    if entry.lower() == part.lower() and os.path.isdir(os.path.join(base_dir, entry)):
                                        base_dir = os.path.join(base_dir, entry)
                                        found = True
                                        break
                            if not found:
                                break

                for entry in os.listdir(base_dir):
                    if entry not in MOD_CATEGORIES:
                        continue
                    src_cat_dir = os.path.join(base_dir, entry)
                    if not os.path.isdir(src_cat_dir):
                        continue

                    dest_cat_dir = os.path.join(usermods_path, entry)
                    os.makedirs(dest_cat_dir, exist_ok=True)

                    # Each subfolder/file inside the category is a mod
                    for mod_entry in os.listdir(src_cat_dir):
                        src_mod = os.path.join(src_cat_dir, mod_entry)
                        dest_mod = os.path.join(dest_cat_dir, mod_entry)

                        if os.path.exists(dest_mod):
                            # Skip duplicates silently
                            continue

                        try:
                            if os.path.isdir(src_mod):
                                shutil.copytree(src_mod, dest_mod)
                            else:
                                shutil.copy2(src_mod, dest_mod)
                            installed.append((mod_entry, entry))
                        except Exception:
                            pass

    except Exception as e:
        messagebox.showerror("Fehler", f"Modpack-Installation fehlgeschlagen:\n{e}")

    return installed


def install_mod_from_zip(zip_path, category, usermods_path):
    """Extract a ZIP mod into the correct category folder."""
    dest_dir = os.path.join(usermods_path, category)
    os.makedirs(dest_dir, exist_ok=True)

    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            # Get the top-level entries (normalize backslashes)
            top_entries = set()
            for n in _normalize_zip_paths(zf.namelist()):
                parts = n.strip("/").split("/")
                if parts[0]:
                    top_entries.add(parts[0])

            if len(top_entries) == 1:
                # ZIP has a single root folder — extract contents to category
                root = list(top_entries)[0]
                mod_dest = os.path.join(dest_dir, root)
                if os.path.exists(mod_dest):
                    messagebox.showerror("Fehler",
                        f"Mod-Ordner '{root}' existiert bereits in {category}.")
                    return False
                _extract_zip_normalized(zf, dest_dir)
            else:
                # ZIP has loose files — create folder from zip name
                zip_name = Path(zip_path).stem
                mod_dest = os.path.join(dest_dir, zip_name)
                if os.path.exists(mod_dest):
                    messagebox.showerror("Fehler",
                        f"Mod-Ordner '{zip_name}' existiert bereits in {category}.")
                    return False
                os.makedirs(mod_dest, exist_ok=True)
                _extract_zip_normalized(zf, mod_dest)

        return True
    except Exception as e:
        messagebox.showerror("Fehler", f"ZIP-Extraktion fehlgeschlagen:\n{e}")
        return False


# ─── GUI ─────────────────────────────────────────────────────────────────────
class ReTHAWedLauncher(tk.Tk):
    def __init__(self):
        super().__init__()

        self.config = load_config()
        self.mods = []
        self.filtered_mods = []
        self.current_filter = "Alle"
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.apply_filters())

        # ── Window Setup ─────────────────────────────────────────────────
        self.title("reTHAWed Mod Launcher")
        self.configure(bg=Colors.BG_DARK)
        self.geometry(f"{self.config['window_width']}x{self.config['window_height']}")
        self.minsize(900, 600)

        # Try to set icon (won't crash if not available)
        try:
            self.iconname("reTHAWed")
        except Exception:
            pass

        self._build_ui()
        self._refresh_mods()

    # ── UI BUILDING ──────────────────────────────────────────────────────
    def _build_ui(self):
        # ── Top Bar ──────────────────────────────────────────────────────
        top_bar = tk.Frame(self, bg=Colors.BG_PANEL, height=60)
        top_bar.pack(fill=tk.X, padx=0, pady=0)
        top_bar.pack_propagate(False)

        # Title
        title_frame = tk.Frame(top_bar, bg=Colors.BG_PANEL)
        title_frame.pack(side=tk.LEFT, padx=15, pady=8)

        tk.Label(title_frame, text="reTHAWed", font=("Consolas", 20, "bold"),
                 fg=Colors.NEON_CYAN, bg=Colors.BG_PANEL).pack(side=tk.LEFT)
        tk.Label(title_frame, text=" MOD LAUNCHER", font=("Consolas", 20),
                 fg=Colors.NEON_PINK, bg=Colors.BG_PANEL).pack(side=tk.LEFT)

        # Top right buttons
        btn_frame = tk.Frame(top_bar, bg=Colors.BG_PANEL)
        btn_frame.pack(side=tk.RIGHT, padx=15, pady=8)

        self._make_button(btn_frame, "SPIEL STARTEN", Colors.NEON_GREEN,
                          self._launch_game).pack(side=tk.RIGHT, padx=5)
        self._make_button(btn_frame, "EINSTELLUNGEN", Colors.NEON_PURPLE,
                          self._open_settings).pack(side=tk.RIGHT, padx=5)
        self._make_button(btn_frame, "ZIP INSTALLIEREN", Colors.NEON_CYAN,
                          self._install_zip).pack(side=tk.RIGHT, padx=5)

        # ── Neon separator line ──────────────────────────────────────────
        sep = tk.Frame(self, bg=Colors.NEON_CYAN, height=1)
        sep.pack(fill=tk.X)

        # ── Main Content ─────────────────────────────────────────────────
        main_frame = tk.Frame(self, bg=Colors.BG_DARK)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # ── Left Sidebar: Category Filter ────────────────────────────────
        sidebar = tk.Frame(main_frame, bg=Colors.BG_PANEL, width=180)
        sidebar.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
        sidebar.pack_propagate(False)

        tk.Label(sidebar, text="KATEGORIEN", font=("Consolas", 11, "bold"),
                 fg=Colors.NEON_PURPLE, bg=Colors.BG_PANEL).pack(pady=(12, 8), padx=10, anchor="w")

        # Scrollable category list
        cat_canvas = tk.Canvas(sidebar, bg=Colors.BG_PANEL, highlightthickness=0)
        cat_scrollbar = tk.Scrollbar(sidebar, orient=tk.VERTICAL, command=cat_canvas.yview,
                                     bg=Colors.BG_DARK, troughcolor=Colors.BG_PANEL)
        self.cat_frame = tk.Frame(cat_canvas, bg=Colors.BG_PANEL)

        self.cat_frame.bind("<Configure>",
            lambda e: cat_canvas.configure(scrollregion=cat_canvas.bbox("all")))
        cat_canvas.create_window((0, 0), window=self.cat_frame, anchor="nw")
        cat_canvas.configure(yscrollcommand=cat_scrollbar.set)

        cat_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        cat_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Enable mousewheel scrolling on category canvas
        def _on_cat_mousewheel(event):
            cat_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        cat_canvas.bind("<MouseWheel>", _on_cat_mousewheel)
        self.cat_frame.bind("<MouseWheel>", _on_cat_mousewheel)

        self.cat_buttons = {}
        self._build_category_buttons()

        # ── Right: Mod List + Search ─────────────────────────────────────
        right_frame = tk.Frame(main_frame, bg=Colors.BG_DARK)
        right_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Search bar
        search_frame = tk.Frame(right_frame, bg=Colors.BG_DARK)
        search_frame.pack(fill=tk.X, pady=(0, 8))

        tk.Label(search_frame, text="SUCHE:", font=("Consolas", 10, "bold"),
                 fg=Colors.NEON_CYAN, bg=Colors.BG_DARK).pack(side=tk.LEFT, padx=(0, 8))

        search_entry = tk.Entry(search_frame, textvariable=self.search_var,
                                font=("Consolas", 11), bg=Colors.BG_INPUT,
                                fg=Colors.TEXT_PRIMARY, insertbackground=Colors.NEON_CYAN,
                                relief=tk.FLAT, bd=0, highlightthickness=1,
                                highlightcolor=Colors.NEON_CYAN,
                                highlightbackground=Colors.BORDER)
        search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=5, padx=(0, 10))

        # Stats label
        self.stats_label = tk.Label(search_frame, text="", font=("Consolas", 9),
                                    fg=Colors.TEXT_SECONDARY, bg=Colors.BG_DARK)
        self.stats_label.pack(side=tk.RIGHT)

        # ── Mod List Header ──────────────────────────────────────────────
        header_frame = tk.Frame(right_frame, bg=Colors.BG_CARD)
        header_frame.pack(fill=tk.X, pady=(0, 2))

        headers = [
            ("STATUS",    60),
            ("MOD NAME",  0),   # 0 = expand
            ("KATEGORIE", 140),
            ("DATEIEN",   70),
            ("GRÖSSE",    80),
            ("AKTION",    130),
        ]

        for i, (text, width) in enumerate(headers):
            lbl = tk.Label(header_frame, text=text, font=("Consolas", 9, "bold"),
                           fg=Colors.NEON_CYAN, bg=Colors.BG_CARD, anchor="w")
            if width > 0:
                lbl.configure(width=width // 8)
            if i == 1:
                lbl.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5, pady=6)
            else:
                lbl.pack(side=tk.LEFT, padx=5, pady=6)

        # ── Scrollable Mod List ──────────────────────────────────────────
        list_container = tk.Frame(right_frame, bg=Colors.BG_DARK)
        list_container.pack(fill=tk.BOTH, expand=True)

        self.mod_canvas = tk.Canvas(list_container, bg=Colors.BG_DARK,
                                    highlightthickness=0, bd=0)
        scrollbar = tk.Scrollbar(list_container, orient=tk.VERTICAL,
                                 command=self.mod_canvas.yview,
                                 bg=Colors.BG_DARK, troughcolor=Colors.BG_PANEL)

        self.mod_list_frame = tk.Frame(self.mod_canvas, bg=Colors.BG_DARK)
        self.mod_list_frame.bind("<Configure>",
            lambda e: self.mod_canvas.configure(scrollregion=self.mod_canvas.bbox("all")))

        self.mod_canvas.create_window((0, 0), window=self.mod_list_frame, anchor="nw",
                                      tags="mod_frame")
        self.mod_canvas.configure(yscrollcommand=scrollbar.set)

        # Resize inner frame width with canvas
        self.mod_canvas.bind("<Configure>", self._on_canvas_resize)

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.mod_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Mousewheel scrolling
        def _on_mousewheel(event):
            self.mod_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        self.mod_canvas.bind("<MouseWheel>", _on_mousewheel)
        self.mod_list_frame.bind("<MouseWheel>", _on_mousewheel)

        # ── Bottom Status Bar ────────────────────────────────────────────
        status_bar = tk.Frame(self, bg=Colors.BG_PANEL, height=30)
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)
        status_bar.pack_propagate(False)

        self.status_label = tk.Label(status_bar, text="Bereit.", font=("Consolas", 9),
                                     fg=Colors.TEXT_SECONDARY, bg=Colors.BG_PANEL,
                                     anchor="w")
        self.status_label.pack(side=tk.LEFT, padx=10, fill=tk.X)

        self.path_label = tk.Label(status_bar, text=self.config["usermods_path"],
                                   font=("Consolas", 8), fg=Colors.TEXT_DIM,
                                   bg=Colors.BG_PANEL, anchor="e")
        self.path_label.pack(side=tk.RIGHT, padx=10)

    def _on_canvas_resize(self, event):
        self.mod_canvas.itemconfigure("mod_frame", width=event.width)

    def _build_category_buttons(self):
        # Clear old buttons
        for w in self.cat_frame.winfo_children():
            w.destroy()
        self.cat_buttons.clear()

        all_cats = ["Alle"] + MOD_CATEGORIES
        for cat in all_cats:
            btn = tk.Label(self.cat_frame, text=cat, font=("Consolas", 10),
                           fg=Colors.TEXT_SECONDARY, bg=Colors.BG_PANEL,
                           anchor="w", padx=12, pady=4, cursor="hand2")
            btn.pack(fill=tk.X, pady=1)
            btn.bind("<Button-1>", lambda e, c=cat: self._select_category(c))
            btn.bind("<Enter>", lambda e, b=btn: b.configure(bg=Colors.BG_HOVER))
            btn.bind("<Leave>", lambda e, b=btn, c=cat:
                     b.configure(bg=Colors.BG_SELECTED if c == self.current_filter else Colors.BG_PANEL))
            self.cat_buttons[cat] = btn

        # Highlight default
        if "Alle" in self.cat_buttons:
            self.cat_buttons["Alle"].configure(bg=Colors.BG_SELECTED, fg=Colors.NEON_CYAN)

    def _select_category(self, category):
        self.current_filter = category
        for cat, btn in self.cat_buttons.items():
            if cat == category:
                btn.configure(bg=Colors.BG_SELECTED, fg=Colors.NEON_CYAN)
            else:
                btn.configure(bg=Colors.BG_PANEL, fg=Colors.TEXT_SECONDARY)
        self.apply_filters()

    def _make_button(self, parent, text, color, command):
        btn = tk.Label(parent, text=text, font=("Consolas", 10, "bold"),
                       fg=Colors.BG_DARK, bg=color, padx=12, pady=5,
                       cursor="hand2", relief=tk.FLAT)
        btn.bind("<Button-1>", lambda e: command())

        def on_enter(e):
            btn.configure(bg=Colors.TEXT_PRIMARY, fg=color)
        def on_leave(e):
            btn.configure(bg=color, fg=Colors.BG_DARK)
        btn.bind("<Enter>", on_enter)
        btn.bind("<Leave>", on_leave)
        return btn

    def _make_small_button(self, parent, text, color, command):
        btn = tk.Label(parent, text=text, font=("Consolas", 9, "bold"),
                       fg=color, bg=Colors.BG_CARD, padx=8, pady=2,
                       cursor="hand2", relief=tk.FLAT,
                       highlightthickness=1, highlightbackground=color)
        btn.bind("<Button-1>", lambda e: command())

        def on_enter(e):
            btn.configure(bg=color, fg=Colors.BG_DARK)
        def on_leave(e):
            btn.configure(bg=Colors.BG_CARD, fg=color)
        btn.bind("<Enter>", on_enter)
        btn.bind("<Leave>", on_leave)
        return btn

    # ── MOD LIST RENDERING ───────────────────────────────────────────────
    def apply_filters(self):
        search_text = self.search_var.get().strip().lower()
        self.filtered_mods = []

        for mod in self.mods:
            if self.current_filter != "Alle" and mod.category != self.current_filter:
                continue
            if search_text and search_text not in mod.name.lower() and search_text not in mod.category.lower():
                continue
            self.filtered_mods.append(mod)

        self._render_mod_list()

    def _render_mod_list(self):
        # Clear the frame
        for w in self.mod_list_frame.winfo_children():
            w.destroy()

        if not self.filtered_mods:
            tk.Label(self.mod_list_frame, text="Keine Mods gefunden.",
                     font=("Consolas", 12), fg=Colors.TEXT_DIM,
                     bg=Colors.BG_DARK, pady=40).pack()
            self._update_stats()
            return

        for i, mod in enumerate(self.filtered_mods):
            row_bg = Colors.BG_CARD if i % 2 == 0 else Colors.BG_PANEL
            row = tk.Frame(self.mod_list_frame, bg=row_bg)
            row.pack(fill=tk.X, pady=1)

            # Enable mousewheel on rows
            def _bind_mousewheel(widget):
                widget.bind("<MouseWheel>",
                    lambda e: self.mod_canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))
            _bind_mousewheel(row)

            # Status indicator
            status_color = Colors.NEON_GREEN if mod.enabled else Colors.DANGER
            status_text = "ON" if mod.enabled else "OFF"
            status_lbl = tk.Label(row, text=f" {status_text} ", font=("Consolas", 9, "bold"),
                                  fg=status_color, bg=row_bg, width=6, anchor="center")
            status_lbl.pack(side=tk.LEFT, padx=5, pady=6)
            _bind_mousewheel(status_lbl)

            # Mod name
            name_lbl = tk.Label(row, text=mod.name, font=("Consolas", 10),
                                fg=Colors.TEXT_PRIMARY, bg=row_bg, anchor="w")
            name_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5, pady=6)
            _bind_mousewheel(name_lbl)

            # Category
            cat_lbl = tk.Label(row, text=mod.category, font=("Consolas", 9),
                               fg=Colors.NEON_PURPLE, bg=row_bg, width=16, anchor="w")
            cat_lbl.pack(side=tk.LEFT, padx=5, pady=6)
            _bind_mousewheel(cat_lbl)

            # File count
            file_lbl = tk.Label(row, text=str(mod.file_count), font=("Consolas", 9),
                                fg=Colors.TEXT_SECONDARY, bg=row_bg, width=8, anchor="center")
            file_lbl.pack(side=tk.LEFT, padx=5, pady=6)
            _bind_mousewheel(file_lbl)

            # Size
            size_lbl = tk.Label(row, text=mod.size_display, font=("Consolas", 9),
                                fg=Colors.TEXT_SECONDARY, bg=row_bg, width=9, anchor="e")
            size_lbl.pack(side=tk.LEFT, padx=5, pady=6)
            _bind_mousewheel(size_lbl)

            # Action buttons
            action_frame = tk.Frame(row, bg=row_bg)
            action_frame.pack(side=tk.RIGHT, padx=5, pady=4)
            _bind_mousewheel(action_frame)

            if mod.enabled:
                toggle_text = "DEAKTIVIEREN"
                toggle_color = Colors.WARNING
            else:
                toggle_text = "AKTIVIEREN"
                toggle_color = Colors.NEON_GREEN

            toggle_btn = self._make_small_button(action_frame, toggle_text, toggle_color,
                                                  lambda m=mod: self._toggle_mod(m))
            toggle_btn.pack(side=tk.LEFT, padx=2)

            del_btn = self._make_small_button(action_frame, "X", Colors.DANGER,
                                               lambda m=mod: self._delete_mod(m))
            del_btn.pack(side=tk.LEFT, padx=2)

        self._update_stats()

    def _update_stats(self):
        total = len(self.mods)
        enabled = sum(1 for m in self.mods if m.enabled)
        disabled = total - enabled
        shown = len(self.filtered_mods)
        self.stats_label.configure(
            text=f"{shown} angezeigt  |  {enabled} aktiv  |  {disabled} deaktiviert  |  {total} gesamt"
        )

    # ── ACTIONS ──────────────────────────────────────────────────────────
    def _refresh_mods(self):
        self.status_label.configure(text="Mods werden geladen...", fg=Colors.NEON_CYAN)
        self.update_idletasks()

        self.mods = scan_mods(self.config["usermods_path"])
        self.apply_filters()
        self._update_category_counts()

        self.status_label.configure(
            text=f"{len(self.mods)} Mods geladen aus {self.config['usermods_path']}",
            fg=Colors.SUCCESS
        )

    def _update_category_counts(self):
        counts = {}
        for mod in self.mods:
            counts[mod.category] = counts.get(mod.category, 0) + 1

        for cat, btn in self.cat_buttons.items():
            if cat == "Alle":
                btn.configure(text=f"Alle ({len(self.mods)})")
            elif cat in counts:
                btn.configure(text=f"{cat} ({counts[cat]})")
            else:
                btn.configure(text=cat)

    def _toggle_mod(self, mod):
        if toggle_mod(mod, self.config["usermods_path"]):
            action = "aktiviert" if mod.enabled else "deaktiviert"
            self.status_label.configure(
                text=f"'{mod.name}' wurde {action}.",
                fg=Colors.SUCCESS if mod.enabled else Colors.WARNING
            )
            self._refresh_mods()

    def _delete_mod(self, mod):
        confirm = messagebox.askyesno(
            "Mod löschen",
            f"Mod '{mod.name}' ({mod.category}) wirklich löschen?\n\n"
            f"Pfad: {mod.path}\n"
            f"Dateien: {mod.file_count}\n"
            f"Größe: {mod.size_display}\n\n"
            "Dies kann nicht rückgängig gemacht werden!",
            icon="warning"
        )
        if confirm:
            try:
                if os.path.isdir(mod.path):
                    shutil.rmtree(mod.path)
                else:
                    os.remove(mod.path)
                self.status_label.configure(
                    text=f"'{mod.name}' wurde gelöscht.", fg=Colors.DANGER
                )
                self._refresh_mods()
            except Exception as e:
                messagebox.showerror("Fehler", f"Konnte Mod nicht löschen:\n{e}")

    def _install_zip(self):
        zip_paths = filedialog.askopenfilenames(
            title="Mod-ZIPs auswählen (Mehrfachauswahl möglich)",
            filetypes=[("ZIP Dateien", "*.zip"), ("Alle Dateien", "*.*")]
        )
        if not zip_paths:
            return

        # Phase 1: Auto-detect categories for all ZIPs
        auto_installed = []
        needs_manual = []  # (zip_path, filename) tuples where detection failed

        for zp in zip_paths:
            filename = os.path.basename(zp)
            detected = detect_mod_category(zp)

            if detected == "__MODPACK__":
                # Mod pack with multiple categories — distribute automatically
                pack_results = install_modpack_from_zip(zp, self.config["usermods_path"])
                auto_installed.extend(pack_results)
            elif detected:
                # Single-category mod — auto-install
                if install_mod_from_zip(zp, detected, self.config["usermods_path"]):
                    auto_installed.append((filename, detected))
            else:
                needs_manual.append((zp, filename))

        # Phase 2: Show manual picker only for unrecognized ZIPs
        if needs_manual:
            self._show_manual_category_picker(needs_manual, auto_installed)
        else:
            # All auto-installed
            self._finish_batch_install(auto_installed)

    def _show_manual_category_picker(self, needs_manual, already_installed):
        """Show a dialog to assign categories to ZIPs that couldn't be auto-detected."""
        cat_win = tk.Toplevel(self)
        cat_win.title("Kategorie zuweisen")
        cat_win.configure(bg=Colors.BG_DARK)
        cat_win.geometry("550x600")
        cat_win.transient(self)
        cat_win.grab_set()
        cat_win.resizable(False, True)

        tk.Label(cat_win, text="KATEGORIE ZUWEISEN", font=("Consolas", 14, "bold"),
                 fg=Colors.NEON_CYAN, bg=Colors.BG_DARK).pack(pady=(15, 5))

        if already_installed:
            auto_text = f"{len(already_installed)} Mod(s) automatisch installiert"
            tk.Label(cat_win, text=auto_text, font=("Consolas", 10),
                     fg=Colors.NEON_GREEN, bg=Colors.BG_DARK).pack(pady=(0, 5))

        info_text = f"{len(needs_manual)} Mod(s) konnten nicht erkannt werden:" 
        tk.Label(cat_win, text=info_text, font=("Consolas", 10),
                 fg=Colors.NEON_YELLOW, bg=Colors.BG_DARK).pack(pady=(0, 10))

        # Scrollable area for each unrecognized ZIP
        scroll_frame = tk.Frame(cat_win, bg=Colors.BG_DARK)
        scroll_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=5)

        canvas = tk.Canvas(scroll_frame, bg=Colors.BG_DARK, highlightthickness=0)
        scrollbar = tk.Scrollbar(scroll_frame, orient=tk.VERTICAL, command=canvas.yview,
                                 bg=Colors.BG_DARK, troughcolor=Colors.BG_PANEL)
        inner_frame = tk.Frame(canvas, bg=Colors.BG_DARK)
        inner_frame.bind("<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner_frame, anchor="nw",
                              tags="inner")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.bind("<Configure>",
            lambda e: canvas.itemconfigure("inner", width=e.width))
        canvas.bind("<MouseWheel>",
            lambda e: canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # For each ZIP, show filename + category dropdown
        cat_vars = []  # list of (zip_path, filename, StringVar)
        for zp, filename in needs_manual:
            row = tk.Frame(inner_frame, bg=Colors.BG_CARD)
            row.pack(fill=tk.X, pady=3, padx=5)
            row.bind("<MouseWheel>",
                lambda e: canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

            tk.Label(row, text=filename, font=("Consolas", 10),
                     fg=Colors.TEXT_PRIMARY, bg=Colors.BG_CARD,
                     anchor="w").pack(side=tk.LEFT, padx=8, pady=8, fill=tk.X, expand=True)

            cat_var = tk.StringVar(value=MOD_CATEGORIES[0])
            dropdown = tk.OptionMenu(row, cat_var, *MOD_CATEGORIES)
            dropdown.configure(font=("Consolas", 9), bg=Colors.BG_INPUT,
                               fg=Colors.TEXT_PRIMARY, activebackground=Colors.BG_HOVER,
                               activeforeground=Colors.NEON_CYAN,
                               highlightthickness=0, relief=tk.FLAT)
            dropdown["menu"].configure(font=("Consolas", 9), bg=Colors.BG_INPUT,
                                       fg=Colors.TEXT_PRIMARY,
                                       activebackground=Colors.NEON_CYAN,
                                       activeforeground=Colors.BG_DARK)
            dropdown.pack(side=tk.RIGHT, padx=8, pady=6)

            cat_vars.append((zp, filename, cat_var))

        # Buttons
        def do_install_all():
            manual_installed = []
            for zp, filename, cat_var in cat_vars:
                category = cat_var.get()
                if install_mod_from_zip(zp, category, self.config["usermods_path"]):
                    manual_installed.append((filename, category))
            cat_win.destroy()
            self._finish_batch_install(already_installed + manual_installed)

        btn_frame = tk.Frame(cat_win, bg=Colors.BG_DARK)
        btn_frame.pack(pady=15)

        self._make_button(btn_frame, "ALLE INSTALLIEREN", Colors.NEON_GREEN,
                          do_install_all).pack(side=tk.LEFT, padx=5)
        self._make_button(btn_frame, "ABBRECHEN", Colors.DANGER,
                          cat_win.destroy).pack(side=tk.LEFT, padx=5)

    def _finish_batch_install(self, installed_list):
        """Show summary after batch installation and refresh mod list."""
        count = len(installed_list)
        if count == 0:
            self.status_label.configure(
                text="Keine Mods installiert.", fg=Colors.WARNING
            )
            return

        if count == 1:
            name, cat = installed_list[0]
            self.status_label.configure(
                text=f"'{name}' installiert in {cat}.",
                fg=Colors.SUCCESS
            )
        else:
            # Build summary
            cat_counts = {}
            for name, cat in installed_list:
                cat_counts[cat] = cat_counts.get(cat, 0) + 1
            summary_parts = [f"{v}x {k}" for k, v in cat_counts.items()]
            summary = ", ".join(summary_parts)
            self.status_label.configure(
                text=f"{count} Mods installiert ({summary}).",
                fg=Colors.SUCCESS
            )

        self._refresh_mods()

    def _launch_game(self):
        exe = self.config.get("exe_path", "")
        if not exe or not os.path.isfile(exe):
            messagebox.showinfo(
                "EXE nicht gesetzt",
                "Bitte setze den Pfad zur reTHAWed EXE in den Einstellungen.\n\n"
                "Klicke auf EINSTELLUNGEN und wähle die ReTHLaunch.exe aus."
            )
            self._open_settings()
            return

        try:
            subprocess.Popen([exe], cwd=os.path.dirname(exe))
            self.status_label.configure(text="reTHAWed gestartet!", fg=Colors.NEON_GREEN)
        except Exception as e:
            messagebox.showerror("Fehler", f"Konnte Spiel nicht starten:\n{e}")

    def _open_settings(self):
        settings_win = tk.Toplevel(self)
        settings_win.title("Einstellungen")
        settings_win.configure(bg=Colors.BG_DARK)
        settings_win.geometry("600x280")
        settings_win.transient(self)
        settings_win.grab_set()
        settings_win.resizable(False, False)

        tk.Label(settings_win, text="EINSTELLUNGEN", font=("Consolas", 14, "bold"),
                 fg=Colors.NEON_CYAN, bg=Colors.BG_DARK).pack(pady=(15, 15))

        # UserMods path
        path_frame = tk.Frame(settings_win, bg=Colors.BG_DARK)
        path_frame.pack(fill=tk.X, padx=20, pady=5)

        tk.Label(path_frame, text="UserMods Pfad:", font=("Consolas", 10),
                 fg=Colors.TEXT_SECONDARY, bg=Colors.BG_DARK).pack(anchor="w")

        mods_var = tk.StringVar(value=self.config["usermods_path"])
        mods_entry_frame = tk.Frame(path_frame, bg=Colors.BG_DARK)
        mods_entry_frame.pack(fill=tk.X, pady=2)

        mods_entry = tk.Entry(mods_entry_frame, textvariable=mods_var,
                              font=("Consolas", 10), bg=Colors.BG_INPUT,
                              fg=Colors.TEXT_PRIMARY, insertbackground=Colors.NEON_CYAN,
                              relief=tk.FLAT, highlightthickness=1,
                              highlightcolor=Colors.NEON_CYAN,
                              highlightbackground=Colors.BORDER)
        mods_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=4)

        def browse_mods():
            d = filedialog.askdirectory(title="UserMods Ordner wählen")
            if d:
                mods_var.set(d)

        self._make_small_button(mods_entry_frame, "...", Colors.NEON_CYAN,
                                browse_mods).pack(side=tk.RIGHT, padx=(5, 0))

        # EXE path
        exe_frame = tk.Frame(settings_win, bg=Colors.BG_DARK)
        exe_frame.pack(fill=tk.X, padx=20, pady=5)

        tk.Label(exe_frame, text="reTHAWed EXE:", font=("Consolas", 10),
                 fg=Colors.TEXT_SECONDARY, bg=Colors.BG_DARK).pack(anchor="w")

        exe_var = tk.StringVar(value=self.config.get("exe_path", ""))
        exe_entry_frame = tk.Frame(exe_frame, bg=Colors.BG_DARK)
        exe_entry_frame.pack(fill=tk.X, pady=2)

        exe_entry = tk.Entry(exe_entry_frame, textvariable=exe_var,
                             font=("Consolas", 10), bg=Colors.BG_INPUT,
                             fg=Colors.TEXT_PRIMARY, insertbackground=Colors.NEON_CYAN,
                             relief=tk.FLAT, highlightthickness=1,
                             highlightcolor=Colors.NEON_CYAN,
                             highlightbackground=Colors.BORDER)
        exe_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=4)

        def browse_exe():
            f = filedialog.askopenfilename(
                title="reTHAWed EXE wählen",
                filetypes=[("EXE Dateien", "*.exe"), ("Alle Dateien", "*.*")]
            )
            if f:
                exe_var.set(f)

        self._make_small_button(exe_entry_frame, "...", Colors.NEON_CYAN,
                                browse_exe).pack(side=tk.RIGHT, padx=(5, 0))

        # Save button
        def save_settings():
            self.config["usermods_path"] = mods_var.get()
            self.config["exe_path"] = exe_var.get()
            save_config(self.config)
            self.path_label.configure(text=self.config["usermods_path"])
            settings_win.destroy()
            self._refresh_mods()
            self.status_label.configure(text="Einstellungen gespeichert.", fg=Colors.SUCCESS)

        btn_frame = tk.Frame(settings_win, bg=Colors.BG_DARK)
        btn_frame.pack(pady=15)
        self._make_button(btn_frame, "SPEICHERN", Colors.NEON_GREEN,
                          save_settings).pack(side=tk.LEFT, padx=5)
        self._make_button(btn_frame, "ABBRECHEN", Colors.DANGER,
                          settings_win.destroy).pack(side=tk.LEFT, padx=5)


# ─── MAIN ────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = ReTHAWedLauncher()
    app.mainloop()
