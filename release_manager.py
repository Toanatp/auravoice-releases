#!/usr/bin/env python3
"""
AuraVoice Studio Release Manager - GUI tool để quản lý release updates.
Dark Mode Professional UI

Chạy script này trong thư mục auravoice-releases:
    python release_manager.py
"""

import hashlib
import json
import os
import re
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

# Constants - AuraVoice Studio specific
APP_NAME = "AuraVoice Studio"
APP_SHORT_NAME = "auravoice"
DEFAULT_UPDATE_FOLDER = "auravoice_file_update"
DEFAULT_AVU_NAME = "auravoice_update.avu"  # AuraVoice Update format
DEFAULT_APPCAST = "appcast.xml"

# Đường dẫn tuyệt đối đến thư mục chứa script này
SCRIPT_DIR = Path(__file__).resolve().parent

# Private key paths - ưu tiên file trong cùng thư mục với script
PRIVATE_KEY_FILENAME = "update_private_key.pem"
LOCAL_PRIVATE_KEY_PATH = SCRIPT_DIR / PRIVATE_KEY_FILENAME  # Ưu tiên 1: cùng thư mục với script
FALLBACK_PRIVATE_KEY_PATH = SCRIPT_DIR.parent / "tools" / PRIVATE_KEY_FILENAME  # Ưu tiên 2: ../tools/

# GitHub Repository - Thay đổi theo repo của bạn
GITHUB_REPO = "Toanatp/auravoice-releases"
GITHUB_BASE_URL = f"https://github.com/{GITHUB_REPO}"

# Dark Theme Colors
COLORS = {
    "bg_dark": "#161B22",
    "bg_medium": "#1D2430",
    "bg_light": "#30363D",
    "bg_input": "#21262D",
    "fg_primary": "#E0E6F1",
    "fg_secondary": "#8B949E",
    "fg_muted": "#6E7681",
    "accent": "#08D9D6",
    "accent_hover": "#22e0da",
    "success": "#22C55E",
    "warning": "#F59E0B",
    "error": "#EF4444",
    "border": "#30363D",
}


def setup_dark_theme(root):
    """Cấu hình dark theme cho ttk widgets."""
    style = ttk.Style()
    
    # Configure main theme
    style.theme_use('clam')
    
    # Frame styles
    style.configure("TFrame", background=COLORS["bg_dark"])
    style.configure("Card.TFrame", background=COLORS["bg_medium"])
    
    # Label styles
    style.configure("TLabel", background=COLORS["bg_dark"], foreground=COLORS["fg_primary"], font=("Segoe UI", 10))
    style.configure("Title.TLabel", font=("Segoe UI", 11, "bold"), foreground=COLORS["fg_primary"])
    style.configure("Muted.TLabel", foreground=COLORS["fg_muted"])
    style.configure("Warning.TLabel", foreground=COLORS["warning"], font=("Segoe UI", 10, "bold"))
    style.configure("Card.TLabel", background=COLORS["bg_medium"])
    
    # Entry styles
    style.configure("TEntry", fieldbackground=COLORS["bg_input"], foreground=COLORS["fg_primary"],
                   insertcolor=COLORS["fg_primary"], borderwidth=1)
    style.map("TEntry", fieldbackground=[("focus", COLORS["bg_light"])])
    
    # Button styles
    style.configure("TButton", background=COLORS["bg_light"], foreground=COLORS["fg_primary"],
                   font=("Segoe UI", 10), padding=(15, 8), borderwidth=0)
    style.map("TButton", background=[("active", COLORS["accent"]), ("pressed", COLORS["accent_hover"])])
    
    style.configure("Accent.TButton", background=COLORS["accent"], foreground=COLORS["bg_dark"], font=("Segoe UI", 10, "bold"))
    style.map("Accent.TButton", background=[("active", COLORS["accent_hover"])])
    
    style.configure("Success.TButton", background=COLORS["success"], foreground=COLORS["bg_dark"])
    style.configure("Warning.TButton", background=COLORS["warning"], foreground=COLORS["bg_dark"])
    
    # LabelFrame styles
    style.configure("TLabelframe", background=COLORS["bg_medium"], borderwidth=1, relief="flat")
    style.configure("TLabelframe.Label", background=COLORS["bg_medium"], foreground=COLORS["accent"],
                   font=("Segoe UI", 10, "bold"))
    
    # Treeview styles
    style.configure("Treeview", background=COLORS["bg_input"], foreground=COLORS["fg_primary"],
                   fieldbackground=COLORS["bg_input"], borderwidth=0, font=("Consolas", 9))
    style.configure("Treeview.Heading", background=COLORS["bg_light"], foreground=COLORS["fg_primary"],
                   font=("Segoe UI", 9, "bold"))
    style.map("Treeview", background=[("selected", COLORS["accent"])])
    
    # Scrollbar
    style.configure("TScrollbar", background=COLORS["bg_light"], troughcolor=COLORS["bg_dark"])
    
    # Combobox
    style.configure("TCombobox", fieldbackground=COLORS["bg_input"], background=COLORS["bg_light"],
                   foreground=COLORS["fg_primary"])
    
    # Separator
    style.configure("TSeparator", background=COLORS["border"])
    
    root.configure(bg=COLORS["bg_dark"])


def compute_sha256(file_path: Path) -> str:
    """Tính SHA256 hash của file."""
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    return sha256.hexdigest().upper()


def sign_file_with_nacl(file_path: Path, private_key_path: Path) -> Optional[str]:
    """Ký file với Ed25519 private key sử dụng PyNaCl."""
    try:
        from nacl.signing import SigningKey
        import base64
    except ImportError:
        return None
    
    pem_content = private_key_path.read_text()
    lines = pem_content.strip().split('\n')
    key_lines = [l for l in lines if not l.startswith('-----')]
    key_b64 = ''.join(key_lines)
    key_bytes = base64.b64decode(key_b64)
    
    if len(key_bytes) == 64:
        seed = key_bytes[:32]
    elif len(key_bytes) == 32:
        seed = key_bytes
    else:
        seed = key_bytes[-32:]
    
    signing_key = SigningKey(seed)
    file_data = file_path.read_bytes()
    signed = signing_key.sign(file_data)
    return base64.b64encode(signed.signature).decode('ascii')


def create_avu_package(source_folder: Path, output_path: Path) -> bool:
    """Tạo file .avu (AuraVoice Update) từ thư mục source."""
    try:
        manifest_path = source_folder / "manifest.json"
        files_folder = source_folder / "files"
        
        if not manifest_path.exists():
            raise FileNotFoundError("manifest.json không tồn tại")
        
        with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            zf.write(manifest_path, "manifest.json")
            if files_folder.exists():
                for file_path in files_folder.rglob("*"):
                    if file_path.is_file():
                        arcname = file_path.relative_to(source_folder)
                        zf.write(file_path, arcname)
        return True
    except Exception as e:
        print(f"Lỗi tạo .avu: {e}")
        return False


def git_commit_and_push(work_dir: Path, version: str, files_to_commit: list) -> tuple[bool, str]:
    """Commit và push changes lên Git."""
    try:
        result = subprocess.run(['git', 'status'], capture_output=True, text=True, cwd=work_dir)
        if result.returncode != 0:
            return False, "Không phải git repository"
        
        for file in files_to_commit:
            subprocess.run(['git', 'add', str(file)], capture_output=True, text=True, cwd=work_dir)
        
        commit_msg = f"Release {APP_NAME} version {version}"
        result = subprocess.run(['git', 'commit', '-m', commit_msg], capture_output=True, text=True, cwd=work_dir)
        if result.returncode != 0 and "nothing to commit" not in result.stdout:
            return False, f"Lỗi commit: {result.stderr}"
        
        result = subprocess.run(['git', 'push'], capture_output=True, text=True, cwd=work_dir)
        if result.returncode != 0:
            return False, f"Lỗi push: {result.stderr}"
        
        return True, f"Đã push thành công! Commit: {commit_msg}"
    except Exception as e:
        return False, str(e)


def update_appcast_xml(appcast_path: Path, version: str, download_url: str, sha256: str, 
                       signature: str, file_size: int, release_notes_url: str, title: str,
                       build_number: str = "") -> bool:
    """Cập nhật file appcast.xml với thông tin release mới."""
    try:
        content = appcast_path.read_text(encoding='utf-8')
        
        # Update URL - AuraVoice uses .avu extension
        content = re.sub(r'url="[^"]*auravoice_update\.avu"', f'url="{download_url}"', content)
        content = re.sub(r'sparkle:version="[^"]*"', f'sparkle:version="{version}"', content)
        content = re.sub(r'sparkle:shortVersionString="[^"]*"', f'sparkle:shortVersionString="{version}"', content)
        content = re.sub(r'sparkle:sha256="[^"]*"', f'sparkle:sha256="{sha256}"', content)
        content = re.sub(r'sparkle:edSignature="[^"]*"', f'sparkle:edSignature="{signature}"', content)
        content = re.sub(r'length="[^"]*"', f'length="{file_size}"', content)
        
        if build_number:
            content = re.sub(r'sparkle:osBuild="[^"]*"', f'sparkle:osBuild="{build_number}"', content)
        
        content = re.sub(r'<sparkle:releaseNotesLink>[^<]*</sparkle:releaseNotesLink>',
                        f'<sparkle:releaseNotesLink>{release_notes_url}</sparkle:releaseNotesLink>', content)
        content = re.sub(r'(<item>\s*<title>)[^<]*(</title>)', f'\\g<1>{title}\\g<2>', content)
        
        pub_date = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
        content = re.sub(r'<pubDate>[^<]*</pubDate>', f'<pubDate>{pub_date}</pubDate>', content)
        
        appcast_path.write_text(content, encoding='utf-8')
        return True
    except Exception as e:
        print(f"Lỗi: {e}")
        return False


class ManifestEditorDialog:
    """Dialog để chỉnh sửa manifest.json."""
    
    def __init__(self, parent, manifest_path: Path, version: str = ""):
        self.dialog = tk.Toplevel(parent)
        self.dialog.title(f"{APP_NAME} - Manifest Editor")
        self.dialog.geometry("900x550")
        self.dialog.configure(bg=COLORS["bg_dark"])
        self.dialog.transient(parent)
        self.dialog.grab_set()
        
        self.manifest_path = manifest_path
        self.files_data = []
        self.version_var = tk.StringVar(value=version)
        
        setup_dark_theme(self.dialog)
        self._create_ui()
        self._load_manifest()
    
    def _create_ui(self):
        main = ttk.Frame(self.dialog, padding=15)
        main.pack(fill=tk.BOTH, expand=True)
        
        # Header
        header = ttk.Frame(main)
        header.pack(fill=tk.X, pady=(0, 15))
        ttk.Label(header, text="📄 Manifest Editor", style="Title.TLabel").pack(side=tk.LEFT)
        
        # Version row
        ver_frame = ttk.Frame(main)
        ver_frame.pack(fill=tk.X, pady=(0, 10))
        ttk.Label(ver_frame, text="Version:").pack(side=tk.LEFT)
        ver_entry = tk.Entry(ver_frame, textvariable=self.version_var, width=15, 
                            bg=COLORS["bg_input"], fg=COLORS["fg_primary"], 
                            insertbackground=COLORS["fg_primary"], relief="flat", font=("Consolas", 11))
        ver_entry.pack(side=tk.LEFT, padx=(10, 0))
        
        # Content area
        content = ttk.Frame(main)
        content.pack(fill=tk.BOTH, expand=True)
        
        # Treeview
        tree_frame = ttk.Frame(content)
        tree_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        columns = ("source", "target", "type", "hash")
        self.tree = ttk.Treeview(tree_frame, columns=columns, show="headings", height=12)
        self.tree.heading("source", text="Source")
        self.tree.heading("target", text="Target")
        self.tree.heading("type", text="Type")
        self.tree.heading("hash", text="Hash")
        self.tree.column("source", width=220)
        self.tree.column("target", width=180)
        self.tree.column("type", width=70)
        self.tree.column("hash", width=180)
        
        scrollbar = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Buttons panel
        btn_panel = ttk.Frame(content, padding=(15, 0, 0, 0))
        btn_panel.pack(side=tk.RIGHT, fill=tk.Y)
        
        ttk.Button(btn_panel, text="➕ Thêm File", command=self._add_file, width=16).pack(pady=3, fill=tk.X)
        ttk.Button(btn_panel, text="📁 Thêm Thư mục", command=self._add_directory, width=16).pack(pady=3, fill=tk.X)
        ttk.Separator(btn_panel, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=12)
        ttk.Button(btn_panel, text="✏️ Sửa", command=self._edit_selected, width=16).pack(pady=3, fill=tk.X)
        ttk.Button(btn_panel, text="🗑️ Xóa", command=self._delete_selected, width=16).pack(pady=3, fill=tk.X)
        ttk.Button(btn_panel, text="🔄 Tính Hash", command=self._recalculate_hash, width=16).pack(pady=3, fill=tk.X)
        ttk.Separator(btn_panel, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=12)
        ttk.Button(btn_panel, text="💾 Lưu", command=self._save_manifest, style="Accent.TButton", width=16).pack(pady=3, fill=tk.X)
        ttk.Button(btn_panel, text="❌ Đóng", command=self.dialog.destroy, width=16).pack(pady=3, fill=tk.X)

    def _load_manifest(self):
        if not self.manifest_path.exists():
            return
        try:
            with open(self.manifest_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            self.version_var.set(data.get("version", ""))
            self.files_data = data.get("files", [])
            self._refresh_tree()
        except Exception as e:
            messagebox.showerror("Lỗi", f"Không thể đọc manifest:\n{e}")
    
    def _refresh_tree(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for f in self.files_data:
            h = f.get("hash", "")[:35] + "..." if len(f.get("hash", "")) > 35 else f.get("hash", "")
            self.tree.insert("", tk.END, values=(f.get("source", ""), f.get("target", ""), f.get("type", "file"), h))
    
    def _add_file(self):
        dialog = FileEntryDialog(self.dialog, self.manifest_path.parent, "file")
        if dialog.result:
            self.files_data.append(dialog.result)
            self._refresh_tree()
    
    def _add_directory(self):
        dialog = FileEntryDialog(self.dialog, self.manifest_path.parent, "directory")
        if dialog.result:
            self.files_data.append(dialog.result)
            self._refresh_tree()
    
    def _edit_selected(self):
        selected = self.tree.selection()
        if not selected:
            return
        idx = self.tree.index(selected[0])
        dialog = FileEntryDialog(self.dialog, self.manifest_path.parent, 
                                self.files_data[idx].get("type", "file"), self.files_data[idx])
        if dialog.result:
            self.files_data[idx] = dialog.result
            self._refresh_tree()
    
    def _delete_selected(self):
        selected = self.tree.selection()
        if selected and messagebox.askyesno("Xác nhận", "Xóa item này?"):
            del self.files_data[self.tree.index(selected[0])]
            self._refresh_tree()
    
    def _recalculate_hash(self):
        selected = self.tree.selection()
        if not selected:
            return
        idx = self.tree.index(selected[0])
        if self.files_data[idx].get("type") == "directory":
            return
        source_path = self.manifest_path.parent / self.files_data[idx].get("source", "")
        if source_path.exists():
            self.files_data[idx]["hash"] = "sha256:" + compute_sha256(source_path)
            self._refresh_tree()
            messagebox.showinfo("OK", "Đã tính hash!")
    
    def _save_manifest(self):
        data = {
            "version": self.version_var.get().strip(),
            "app_name": APP_NAME,
            "files": self.files_data,
            "remove": [],
            "post_install": {
                "restart_required": True,
                "message": f"{APP_NAME} đã được cập nhật thành công!"
            }
        }
        try:
            with open(self.manifest_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            messagebox.showinfo("OK", "Đã lưu manifest.json!")
            self.dialog.destroy()
        except Exception as e:
            messagebox.showerror("Lỗi", str(e))


class FileEntryDialog:
    """Dialog để thêm/sửa file entry trong manifest."""
    
    def __init__(self, parent, base_path: Path, file_type: str = "file", existing: dict = None):
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("File Entry")
        self.dialog.geometry("550x280")
        self.dialog.configure(bg=COLORS["bg_dark"])
        self.dialog.transient(parent)
        self.dialog.grab_set()
        
        self.base_path = base_path
        self.result = None
        
        self.source_var = tk.StringVar(value=existing.get("source", "") if existing else "")
        self.target_var = tk.StringVar(value=existing.get("target", "") if existing else "")
        self.type_var = tk.StringVar(value=existing.get("type", file_type) if existing else file_type)
        self.hash_var = tk.StringVar(value=existing.get("hash", "") if existing else "")
        
        setup_dark_theme(self.dialog)
        self._create_ui()
        self.dialog.wait_window()
    
    def _create_ui(self):
        main = ttk.Frame(self.dialog, padding=20)
        main.pack(fill=tk.BOTH, expand=True)
        
        # Source
        ttk.Label(main, text="Source:").grid(row=0, column=0, sticky=tk.W, pady=8)
        src_frame = ttk.Frame(main)
        src_frame.grid(row=0, column=1, sticky=tk.EW, pady=8)
        tk.Entry(src_frame, textvariable=self.source_var, width=45, bg=COLORS["bg_input"], 
                fg=COLORS["fg_primary"], insertbackground=COLORS["fg_primary"], relief="flat").pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(src_frame, text="📁", command=self._browse, width=3).pack(side=tk.RIGHT, padx=(5, 0))
        
        # Target
        ttk.Label(main, text="Target:").grid(row=1, column=0, sticky=tk.W, pady=8)
        tk.Entry(main, textvariable=self.target_var, width=50, bg=COLORS["bg_input"],
                fg=COLORS["fg_primary"], insertbackground=COLORS["fg_primary"], relief="flat").grid(row=1, column=1, sticky=tk.EW, pady=8)
        
        # Type
        ttk.Label(main, text="Type:").grid(row=2, column=0, sticky=tk.W, pady=8)
        ttk.Combobox(main, textvariable=self.type_var, values=["file", "directory"], width=15).grid(row=2, column=1, sticky=tk.W, pady=8)
        
        # Hash
        ttk.Label(main, text="Hash:").grid(row=3, column=0, sticky=tk.W, pady=8)
        hash_frame = ttk.Frame(main)
        hash_frame.grid(row=3, column=1, sticky=tk.EW, pady=8)
        tk.Entry(hash_frame, textvariable=self.hash_var, width=45, bg=COLORS["bg_input"],
                fg=COLORS["fg_primary"], insertbackground=COLORS["fg_primary"], relief="flat").pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(hash_frame, text="🔄", command=self._calc_hash, width=3).pack(side=tk.RIGHT, padx=(5, 0))
        
        # Buttons
        btn_frame = ttk.Frame(main)
        btn_frame.grid(row=4, column=0, columnspan=2, pady=20)
        ttk.Button(btn_frame, text="✅ OK", command=self._save, style="Accent.TButton", width=12).pack(side=tk.LEFT, padx=10)
        ttk.Button(btn_frame, text="❌ Hủy", command=self.dialog.destroy, width=12).pack(side=tk.LEFT, padx=10)
        
        main.columnconfigure(1, weight=1)
    
    def _browse(self):
        if self.type_var.get() == "directory":
            path = filedialog.askdirectory(initialdir=self.base_path / "files")
        else:
            path = filedialog.askopenfilename(initialdir=self.base_path / "files")
        if path:
            try:
                rel = Path(path).relative_to(self.base_path)
                self.source_var.set(str(rel).replace("\\", "/"))
                if not self.target_var.get():
                    self.target_var.set(str(rel).replace("files/", "").replace("\\", "/"))
            except:
                self.source_var.set(path)
    
    def _calc_hash(self):
        if self.type_var.get() == "directory":
            return
        source = self.source_var.get()
        if source:
            file_path = self.base_path / source
            if file_path.exists():
                self.hash_var.set("sha256:" + compute_sha256(file_path))
    
    def _save(self):
        if not self.source_var.get() or not self.target_var.get():
            messagebox.showwarning("Cảnh báo", "Nhập đầy đủ Source và Target")
            return
        self.result = {"source": self.source_var.get(), "target": self.target_var.get(), "type": self.type_var.get()}
        if self.type_var.get() == "file" and self.hash_var.get():
            self.result["hash"] = self.hash_var.get()
        self.dialog.destroy()


class ReleaseManagerApp:
    """Main application class cho AuraVoice Studio Release Manager."""
    
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(f"{APP_NAME} Release Manager")
        self.root.geometry("850x800")
        self.root.configure(bg=COLORS["bg_dark"])
        self.root.resizable(True, True)
        
        # Variables
        self.version_var = tk.StringVar(value="2.0.0")
        self.build_number_var = tk.StringVar(value="20000")
        self.title_var = tk.StringVar(value=f"{APP_NAME} 2.0.0")
        self.sha256_var = tk.StringVar()
        self.signature_var = tk.StringVar()
        self.file_size_var = tk.StringVar()
        self.download_url_var = tk.StringVar()
        self.release_notes_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Ready")
        
        # Paths
        self.work_dir = Path.cwd()
        self.update_folder = self.work_dir / DEFAULT_UPDATE_FOLDER
        self.avu_path = self.update_folder / DEFAULT_AVU_NAME
        self.appcast_path = self.work_dir / DEFAULT_APPCAST
        self.manifest_path = self.update_folder / "manifest.json"
        self.private_key_path = None
        
        # Try to find private key - ưu tiên file trong cùng thư mục với script
        possible_key_paths = [
            LOCAL_PRIVATE_KEY_PATH,      # Ưu tiên 1: cùng thư mục với script
            FALLBACK_PRIVATE_KEY_PATH,   # Ưu tiên 2: ../tools/update_private_key.pem
            self.work_dir / "tools" / PRIVATE_KEY_FILENAME,  # Ưu tiên 3: working dir
        ]
        for key_path in possible_key_paths:
            if key_path.exists():
                self.private_key_path = key_path
                break
        
        setup_dark_theme(root)
        self._create_ui()
        self._load_current_values()
        self._load_version_json()
    
    def _load_version_json(self):
        """Load version từ version.json nếu có."""
        version_json = self.work_dir / "version.json"
        if not version_json.exists():
            version_json = self.work_dir.parent / "version.json"
        
        if version_json.exists():
            try:
                with open(version_json, 'r') as f:
                    data = json.load(f)
                if "version" in data:
                    self.version_var.set(data["version"])
                    self.title_var.set(f"{APP_NAME} {data['version']}")
                if "build_number" in data:
                    self.build_number_var.set(str(data["build_number"]))
                self._auto_fill_urls()
            except Exception:
                pass
    
    def _create_entry(self, parent, textvariable, width=50):
        """Create styled entry."""
        entry = tk.Entry(parent, textvariable=textvariable, width=width,
                        bg=COLORS["bg_input"], fg=COLORS["fg_primary"],
                        insertbackground=COLORS["fg_primary"], relief="flat",
                        font=("Consolas", 10), highlightthickness=1,
                        highlightbackground=COLORS["border"], highlightcolor=COLORS["accent"])
        return entry
    
    def _create_ui(self):
        # Main container with scrollbar
        canvas = tk.Canvas(self.root, bg=COLORS["bg_dark"], highlightthickness=0)
        scrollbar = ttk.Scrollbar(self.root, orient="vertical", command=canvas.yview)
        main_frame = ttk.Frame(canvas, padding=20)
        
        main_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=main_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # Enable mouse wheel scrolling
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        canvas.bind_all("<MouseWheel>", _on_mousewheel)
        
        # Header
        header = ttk.Frame(main_frame)
        header.pack(fill=tk.X, pady=(0, 20))
        ttk.Label(header, text=f"🎙️ {APP_NAME} Release Manager", font=("Segoe UI", 16, "bold")).pack(side=tk.LEFT)
        
        # === Section 1: Version Info ===
        self._create_section(main_frame, "📋 Thông tin phiên bản", self._create_version_section)
        
        # === Section 2: Manifest ===
        self._create_section(main_frame, "📄 Manifest.json", self._create_manifest_section)
        
        # === Section 3: Package ===
        self._create_section(main_frame, "📦 Đóng gói", self._create_package_section)
        
        # === Section 4: Security ===
        self._create_section(main_frame, "🔐 SHA256 & Chữ ký", self._create_security_section)
        
        # === Section 5: Appcast ===
        self._create_section(main_frame, "📝 Appcast.xml", self._create_appcast_section)
        
        # === Section 6: Git ===
        self._create_section(main_frame, "🚀 Git & Deploy", self._create_git_section)
        
        # Warning
        warn_frame = ttk.Frame(main_frame)
        warn_frame.pack(fill=tk.X, pady=15)
        tk.Label(warn_frame, text="⚠️ Nhớ upload file .avu lên GitHub Releases trước khi test update!",
                bg=COLORS["bg_dark"], fg=COLORS["warning"], font=("Segoe UI", 11, "bold")).pack()
        
        # Status bar
        status_frame = tk.Frame(main_frame, bg=COLORS["bg_light"], height=35)
        status_frame.pack(fill=tk.X, pady=(10, 0))
        status_frame.pack_propagate(False)
        tk.Label(status_frame, textvariable=self.status_var, bg=COLORS["bg_light"], 
                fg=COLORS["fg_secondary"], font=("Segoe UI", 9), anchor="w", padx=10).pack(fill=tk.BOTH, expand=True)

    def _create_section(self, parent, title, content_func):
        """Create a styled section card."""
        card = tk.Frame(parent, bg=COLORS["bg_medium"], highlightbackground=COLORS["border"], 
                       highlightthickness=1, padx=15, pady=12)
        card.pack(fill=tk.X, pady=8)
        
        # Title
        tk.Label(card, text=title, bg=COLORS["bg_medium"], fg=COLORS["accent"],
                font=("Segoe UI", 11, "bold")).pack(anchor=tk.W, pady=(0, 10))
        
        # Content
        content_func(card)
    
    def _create_version_section(self, parent):
        grid = tk.Frame(parent, bg=COLORS["bg_medium"])
        grid.pack(fill=tk.X)
        
        # Row 1: Version, Build Number & Title
        row1 = tk.Frame(grid, bg=COLORS["bg_medium"])
        row1.pack(fill=tk.X, pady=3)
        tk.Label(row1, text="Version:", bg=COLORS["bg_medium"], fg=COLORS["fg_secondary"], width=12, anchor="w").pack(side=tk.LEFT)
        self._create_entry(row1, self.version_var, 12).pack(side=tk.LEFT)
        tk.Label(row1, text="Build:", bg=COLORS["bg_medium"], fg=COLORS["fg_secondary"], width=6, anchor="e").pack(side=tk.LEFT, padx=(10, 0))
        self._create_entry(row1, self.build_number_var, 8).pack(side=tk.LEFT, padx=(5, 0))
        tk.Label(row1, text="Title:", bg=COLORS["bg_medium"], fg=COLORS["fg_secondary"], width=6, anchor="e").pack(side=tk.LEFT, padx=(10, 0))
        self._create_entry(row1, self.title_var, 25).pack(side=tk.LEFT, padx=(5, 0))
        
        # Row 2: Download URL
        row2 = tk.Frame(grid, bg=COLORS["bg_medium"])
        row2.pack(fill=tk.X, pady=3)
        tk.Label(row2, text="Download URL:", bg=COLORS["bg_medium"], fg=COLORS["fg_secondary"], width=12, anchor="w").pack(side=tk.LEFT)
        self._create_entry(row2, self.download_url_var, 70).pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # Row 3: Release Notes
        row3 = tk.Frame(grid, bg=COLORS["bg_medium"])
        row3.pack(fill=tk.X, pady=3)
        tk.Label(row3, text="Release Notes:", bg=COLORS["bg_medium"], fg=COLORS["fg_secondary"], width=12, anchor="w").pack(side=tk.LEFT)
        self._create_entry(row3, self.release_notes_var, 70).pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # Button
        btn_row = tk.Frame(grid, bg=COLORS["bg_medium"])
        btn_row.pack(fill=tk.X, pady=(10, 0))
        ttk.Button(btn_row, text="🔄 Auto-fill URLs", command=self._auto_fill_urls).pack(side=tk.LEFT)
    
    def _create_manifest_section(self, parent):
        btn_row = tk.Frame(parent, bg=COLORS["bg_medium"])
        btn_row.pack(fill=tk.X)
        ttk.Button(btn_row, text="📝 Chỉnh sửa Manifest", command=self._edit_manifest, width=20).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(btn_row, text="🔄 Sync Version", command=self._sync_manifest_version).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(btn_row, text="📁 Mở thư mục", command=self._open_update_folder).pack(side=tk.LEFT)
    
    def _create_package_section(self, parent):
        btn_row = tk.Frame(parent, bg=COLORS["bg_medium"])
        btn_row.pack(fill=tk.X)
        ttk.Button(btn_row, text="📦 Bước 1: Tạo file .avu", command=self._create_avu, style="Accent.TButton", width=25).pack(side=tk.LEFT)
    
    def _create_security_section(self, parent):
        grid = tk.Frame(parent, bg=COLORS["bg_medium"])
        grid.pack(fill=tk.X)
        
        # SHA256
        row1 = tk.Frame(grid, bg=COLORS["bg_medium"])
        row1.pack(fill=tk.X, pady=3)
        tk.Label(row1, text="SHA256:", bg=COLORS["bg_medium"], fg=COLORS["fg_secondary"], width=10, anchor="w").pack(side=tk.LEFT)
        self._create_entry(row1, self.sha256_var, 70).pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # File size
        row2 = tk.Frame(grid, bg=COLORS["bg_medium"])
        row2.pack(fill=tk.X, pady=3)
        tk.Label(row2, text="File size:", bg=COLORS["bg_medium"], fg=COLORS["fg_secondary"], width=10, anchor="w").pack(side=tk.LEFT)
        self._create_entry(row2, self.file_size_var, 20).pack(side=tk.LEFT)
        
        # Signature
        row3 = tk.Frame(grid, bg=COLORS["bg_medium"])
        row3.pack(fill=tk.X, pady=3)
        tk.Label(row3, text="Signature:", bg=COLORS["bg_medium"], fg=COLORS["fg_secondary"], width=10, anchor="w").pack(side=tk.LEFT)
        self._create_entry(row3, self.signature_var, 70).pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # Buttons
        btn_row = tk.Frame(grid, bg=COLORS["bg_medium"])
        btn_row.pack(fill=tk.X, pady=(10, 0))
        ttk.Button(btn_row, text="🔢 Bước 2: Tính SHA256", command=self._calculate_sha256, width=22).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(btn_row, text="🔑 Chọn Private Key", command=self._select_private_key).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(btn_row, text="✍️ Bước 3: Ký file", command=self._sign_file, style="Accent.TButton", width=18).pack(side=tk.LEFT)
    
    def _create_appcast_section(self, parent):
        btn_row = tk.Frame(parent, bg=COLORS["bg_medium"])
        btn_row.pack(fill=tk.X)
        ttk.Button(btn_row, text="💾 Bước 4: Cập nhật appcast.xml", command=self._update_appcast, style="Accent.TButton", width=28).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(btn_row, text="📄 Mở appcast.xml", command=self._open_appcast).pack(side=tk.LEFT)
    
    def _create_git_section(self, parent):
        btn_row = tk.Frame(parent, bg=COLORS["bg_medium"])
        btn_row.pack(fill=tk.X)
        ttk.Button(btn_row, text="🚀 Bước 5: Commit & Push", command=self._git_commit_push, style="Accent.TButton", width=22).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(btn_row, text="📋 Git Status", command=self._git_status).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(btn_row, text="🌐 GitHub Releases", command=self._open_github_releases).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(btn_row, text="📂 Mở file .avu", command=self._open_avu_location).pack(side=tk.LEFT)

    def _set_status(self, msg):
        self.status_var.set(msg)
        self.root.update()
    
    def _load_current_values(self):
        if not self.appcast_path.exists():
            self._set_status("⚠️ appcast.xml không tồn tại")
            return
        try:
            content = self.appcast_path.read_text(encoding='utf-8')
            for pattern, var in [
                (r'sparkle:version="([^"]*)"', self.version_var),
                (r'<item>\s*<title>([^<]*)</title>', self.title_var),
                (r'url="([^"]*)"', self.download_url_var),
                (r'<sparkle:releaseNotesLink>([^<]*)</sparkle:releaseNotesLink>', self.release_notes_var),
                (r'sparkle:sha256="([^"]*)"', self.sha256_var),
                (r'sparkle:edSignature="([^"]*)"', self.signature_var),
                (r'length="([^"]*)"', self.file_size_var),
                (r'sparkle:osBuild="([^"]*)"', self.build_number_var),
            ]:
                match = re.search(pattern, content)
                if match:
                    var.set(match.group(1))
            self._set_status("✅ Đã load từ appcast.xml")
        except Exception as e:
            self._set_status(f"❌ Lỗi: {e}")
    
    def _auto_fill_urls(self):
        version = self.version_var.get().strip()
        if not version:
            messagebox.showwarning("Cảnh báo", "Nhập version trước")
            return
        self.download_url_var.set(f"{GITHUB_BASE_URL}/releases/download/{version}/{DEFAULT_AVU_NAME}")
        self.release_notes_var.set(f"{GITHUB_BASE_URL}/releases/tag/{version}")
        self.title_var.set(f"{APP_NAME} {version}")
        self._set_status(f"✅ Auto-fill URLs cho v{version}")
    
    def _edit_manifest(self):
        if not self.manifest_path.exists():
            if messagebox.askyesno("Tạo mới", "Tạo manifest.json mới?"):
                self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
                data = {
                    "version": self.version_var.get(),
                    "app_name": APP_NAME,
                    "files": [],
                    "remove": [],
                    "post_install": {
                        "restart_required": True,
                        "message": f"{APP_NAME} đã được cập nhật thành công!"
                    }
                }
                with open(self.manifest_path, 'w') as f:
                    json.dump(data, f, indent=4, ensure_ascii=False)
            else:
                return
        ManifestEditorDialog(self.root, self.manifest_path, self.version_var.get())
    
    def _sync_manifest_version(self):
        if not self.manifest_path.exists():
            return
        try:
            with open(self.manifest_path, 'r') as f:
                data = json.load(f)
            data["version"] = self.version_var.get().strip()
            data["app_name"] = APP_NAME
            with open(self.manifest_path, 'w') as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            self._set_status(f"✅ Sync version {data['version']}")
        except Exception as e:
            messagebox.showerror("Lỗi", str(e))
    
    def _open_update_folder(self):
        if self.update_folder.exists():
            os.startfile(self.update_folder)
        else:
            messagebox.showwarning("Cảnh báo", f"Thư mục {DEFAULT_UPDATE_FOLDER} không tồn tại")
    
    def _open_appcast(self):
        if self.appcast_path.exists():
            os.startfile(self.appcast_path)
    
    def _open_avu_location(self):
        if self.avu_path.exists():
            subprocess.run(['explorer', '/select,', str(self.avu_path)])
        elif self.update_folder.exists():
            os.startfile(self.update_folder)
    
    def _open_github_releases(self):
        import webbrowser
        webbrowser.open(f"{GITHUB_BASE_URL}/releases/new")
    
    def _create_avu(self):
        if not self.update_folder.exists() or not self.manifest_path.exists():
            messagebox.showerror("Lỗi", f"Thiếu thư mục {DEFAULT_UPDATE_FOLDER} hoặc manifest.json")
            return
        if not messagebox.askyesno("Xác nhận", "Đã cập nhật files mới?\nTiếp tục tạo .avu?"):
            return
        self._set_status("⏳ Đang tạo .avu...")
        if create_avu_package(self.update_folder, self.avu_path):
            size = self.avu_path.stat().st_size
            self.file_size_var.set(str(size))
            self._set_status(f"✅ Đã tạo .avu ({size:,} bytes)")
            messagebox.showinfo("OK", f"Đã tạo {DEFAULT_AVU_NAME}!\nSize: {size:,} bytes")
        else:
            messagebox.showerror("Lỗi", "Không thể tạo .avu")
    
    def _calculate_sha256(self):
        if not self.avu_path.exists():
            messagebox.showerror("Lỗi", f"File {DEFAULT_AVU_NAME} không tồn tại")
            return
        self._set_status("⏳ Đang tính SHA256...")
        sha = compute_sha256(self.avu_path)
        self.sha256_var.set(sha)
        self.file_size_var.set(str(self.avu_path.stat().st_size))
        self._set_status(f"✅ SHA256: {sha[:20]}...")
    
    def _select_private_key(self):
        path = filedialog.askopenfilename(title="Chọn Private Key", filetypes=[("PEM", "*.pem")])
        if path:
            self.private_key_path = Path(path)
            self._set_status(f"🔑 Key: {self.private_key_path.name}")
    
    def _sign_file(self):
        if not self.avu_path.exists():
            messagebox.showerror("Lỗi", f"File {DEFAULT_AVU_NAME} không tồn tại")
            return
        if not self.private_key_path or not self.private_key_path.exists():
            self._select_private_key()
            if not self.private_key_path:
                return
        if not messagebox.askyesno("Xác nhận", f"Ký file với {self.private_key_path.name}?"):
            return
        self._set_status("⏳ Đang ký...")
        sig = sign_file_with_nacl(self.avu_path, self.private_key_path)
        if sig:
            self.signature_var.set(sig)
            self._set_status("✅ Đã ký thành công")
        else:
            messagebox.showerror("Lỗi", "Không thể ký. Kiểm tra PyNaCl và key.")

    def _update_appcast(self):
        version = self.version_var.get().strip()
        sha256 = self.sha256_var.get().strip()
        signature = self.signature_var.get().strip()
        file_size = self.file_size_var.get().strip()
        download_url = self.download_url_var.get().strip()
        build_number = self.build_number_var.get().strip()
        
        missing = []
        if not version: missing.append("Version")
        if not sha256: missing.append("SHA256")
        if not signature: missing.append("Signature")
        if not file_size: missing.append("File size")
        if not download_url: missing.append("Download URL")
        
        if missing:
            messagebox.showerror("Lỗi", f"Thiếu: {', '.join(missing)}")
            return
        
        if not messagebox.askyesno("Xác nhận", f"Cập nhật appcast.xml cho v{version}?"):
            return
        
        self._set_status("⏳ Đang cập nhật appcast...")
        if update_appcast_xml(self.appcast_path, version, download_url, sha256, signature,
                             int(file_size), self.release_notes_var.get(), self.title_var.get(),
                             build_number):
            self._set_status("✅ Đã cập nhật appcast.xml")
            messagebox.showinfo("OK", "Đã cập nhật appcast.xml!")
        else:
            messagebox.showerror("Lỗi", "Không thể cập nhật")
    
    def _git_status(self):
        try:
            result = subprocess.run(['git', 'status'], capture_output=True, text=True, cwd=self.work_dir)
            messagebox.showinfo("Git Status", result.stdout if result.returncode == 0 else result.stderr)
        except Exception as e:
            messagebox.showerror("Lỗi", str(e))
    
    def _git_commit_push(self):
        version = self.version_var.get().strip()
        if not version:
            return
        if not messagebox.askyesno("Xác nhận", f"Commit & Push cho v{version}?"):
            return
        self._set_status("⏳ Đang push...")
        success, msg = git_commit_and_push(self.work_dir, version, [self.appcast_path])
        self._set_status("✅ Đã push!" if success else "❌ Lỗi push")
        if success:
            messagebox.showinfo("Kết quả", msg)
        else:
            messagebox.showerror("Lỗi", msg)


def main():
    root = tk.Tk()
    app = ReleaseManagerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
