# -*- coding: utf-8 -*-
# 作者：晦冥
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import subprocess, os, sys, configparser, winreg, re, traceback
from pathlib import Path
from typing import List, Tuple
import threading

def setup_exception_handling():
    def handle_exception(exc_type, exc_value, exc_traceback):
        if exc_type == KeyboardInterrupt:
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return
        error_msg = f"未捕获的异常:\n类型: {exc_type}\n值: {exc_value}\n{traceback.format_exc()}"
        with open("gui_crash.log", "w", encoding="utf-8") as f:
            f.write(error_msg)
        try:
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("程序错误", f"程序发生未预期的错误:\n{exc_value}\n\n详细信息已保存到 gui_crash.log")
            root.destroy()
        except: pass
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
    sys.excepthook = handle_exception

setup_exception_handling()

def extract_version_from_name(name: str) -> str:
    match = re.search(r'(\d+\.\d+(?:\.\d+)?)', name)
    return match.group(1) if match else name

def _resolve_config_file() -> Path:
    """优先脚本旁 config.ini；仓库布局则回退到 ../config/config.ini。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / "config.ini"
    here = Path(__file__).resolve().parent
    local = here / "config.ini"
    if local.exists():
        return local
    repo = here.parent / "config" / "config.ini"
    if repo.exists():
        return repo
    return local


CONFIG_FILE = _resolve_config_file()


def ensure_default_config():
    config = configparser.ConfigParser()
    config.read(CONFIG_FILE, encoding='utf-8')
    
    default_content = """[bake_global]
resolution = 2048
cage_extrusion = 0.005
margin = 8
auto_cage = True
align_objects = True
remesh_level = 7
merge_angle = 30
use_adaptive_sampling = True
adaptive_threshold = 0.01

[map_基础色]
suffix = Albedo

[map_法线]
suffix = Normal

[map_金属度]
suffix = Metallic

[map_粗糙度]
suffix = Roughness

[map_AO]
suffix = ao

[batch_process]
high_keywords = h,high
low_keywords = l,low
"""
    
    default_config = configparser.ConfigParser()
    default_config.read_string(default_content)
    
    updated = False
    for section in default_config.sections():
        if section not in config:
            config[section] = {}
            updated = True
        for key, value in default_config[section].items():
            if key not in config[section]:
                config[section][key] = value
                updated = True
    
    if 'bake_global' in config:
        if 'use_adaptive_sampling' not in config['bake_global']:
            config['bake_global']['use_adaptive_sampling'] = 'True'
            updated = True
        elif config['bake_global']['use_adaptive_sampling'].lower() != 'true':
            config['bake_global']['use_adaptive_sampling'] = 'True'
            updated = True
    
    if updated or not CONFIG_FILE.exists():
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            config.write(f)

def load_blender_path() -> str:
    ensure_default_config()
    config = configparser.ConfigParser()
    try:
        config.read(CONFIG_FILE, encoding='utf-8')
        if "blender" in config and "exe_path" in config["blender"]:
            path = config["blender"]["exe_path"]
            if Path(path).exists():
                return path
    except: pass
    return ""

def save_blender_path(path: str):
    ensure_default_config()
    config = configparser.ConfigParser()
    config.read(CONFIG_FILE, encoding='utf-8')
    if 'blender' not in config:
        config['blender'] = {}
    config['blender']['exe_path'] = path
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        config.write(f)

class SmoothProgressBarWithText:
    def __init__(self, parent, width=600, height=25):
        self.frame = tk.Frame(parent)
        self.height = height
        self.canvas = tk.Canvas(self.frame, height=height, bg='#d9d9d9', highlightthickness=0)
        self.canvas.pack(fill="x", expand=True)
        self.display_progress = self.actual_progress = self.target_progress = 0
        self.smooth_timer = None
        self.is_updating = False
        self.rect_id = self.canvas.create_rectangle(0, 0, 0, height, fill="#4CAF50", outline="")
        self.text_id = self.canvas.create_text(0, height//2, text="0%", font=("Arial", 10), fill="black", anchor="center")
        self.canvas.bind("<Configure>", self._on_canvas_resize)
        self.canvas.bind("<Destroy>", self._on_destroy)
    
    def _on_destroy(self, event=None):
        if self.smooth_timer:
            self.canvas.after_cancel(self.smooth_timer)
    
    def _on_canvas_resize(self, event=None):
        if not self.canvas.winfo_exists():
            return
        canvas_width = self.canvas.winfo_width()
        if canvas_width > 1:
            self.canvas.coords(self.text_id, canvas_width // 2, self.height // 2)
            self._update_display()
    
    def _update_display(self):
        if not self.canvas.winfo_exists():
            return
        canvas_width = self.canvas.winfo_width()
        if canvas_width <= 1:
            canvas_width = 400
        display_width = int(canvas_width * self.display_progress / 100)
        self.canvas.coords(self.rect_id, 0, 0, display_width, self.height)
        self.canvas.itemconfig(self.text_id, text=f"{int(self.display_progress)}%")
        self.canvas.itemconfig(self.rect_id, fill="#4CAF50")
        self.canvas.update_idletasks()
    
    def _smooth_update(self):
        if not self.canvas.winfo_exists():
            self.is_updating = False
            return
        diff = self.target_progress - self.display_progress
        if diff > 0:
            step = 2.0 if diff > 30 else (1.0 if diff > 10 else (0.5 if diff > 5 else 0.2))
            self.display_progress = min(self.display_progress + step, self.target_progress)
            self._update_display()
            if self.display_progress < self.target_progress:
                self.smooth_timer = self.canvas.after(50, self._smooth_update)
            else:
                self.is_updating = False
        else:
            self.is_updating = False
    
    def _start_smooth_update(self):
        if self.is_updating:
            return
        self.is_updating = True
        if self.smooth_timer:
            self.canvas.after_cancel(self.smooth_timer)
        self.smooth_timer = self.canvas.after(100, self._smooth_update)
    
    def set_actual(self, value):
        if not self.canvas.winfo_exists():
            return
        value = max(0, min(100, float(value)))
        self.actual_progress = value
        if value > self.target_progress:
            self.target_progress = value
        self._start_smooth_update()
    
    def set_direct(self, value):
        if not self.canvas.winfo_exists():
            return
        value = max(0, min(100, float(value)))
        self.actual_progress = self.target_progress = self.display_progress = value
        self._update_display()
    
    def grid(self, **kwargs):
        self.frame.grid(**kwargs)

class ToolTip:
    def __init__(self, widget, text):
        self.widget, self.text, self.tip_window = widget, text, None
        widget.bind('<Enter>', self.show_tip)
        widget.bind('<Leave>', self.hide_tip)
    
    def show_tip(self, event=None):
        if self.tip_window or not self.text:
            return
        x, y, _, _ = self.widget.bbox("insert")
        x = x + self.widget.winfo_rootx() + 25
        y = y + self.widget.winfo_rooty() + 25
        self.tip_window = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        tk.Label(tw, text=self.text, justify=tk.LEFT, background="#ffffe0", relief=tk.SOLID, borderwidth=1, font=("Arial", "9", "normal")).pack(ipadx=1)
    
    def hide_tip(self, event=None):
        tw = self.tip_window
        self.tip_window = None
        if tw:
            tw.destroy()

def center_window(window, width=800, height=700):
    window.update_idletasks()
    screen_width, screen_height = window.winfo_screenwidth(), window.winfo_screenheight()
    x, y = (screen_width // 2) - (width // 2), (screen_height // 2) - (height // 2)
    window.geometry(f'{width}x{height}+{x}+{y}')

def find_blender_installations() -> List[Tuple[str, str]]:
    candidates = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall") as key:
            i = 0
            while True:
                try:
                    subkey_name = winreg.EnumKey(key, i)
                    if "Blender" in subkey_name:
                        with winreg.OpenKey(key, subkey_name) as subkey:
                            try:
                                install_location = winreg.QueryValueEx(subkey, "InstallLocation")[0]
                                version = winreg.QueryValueEx(subkey, "DisplayVersion")[0]
                                exe_path = Path(install_location) / "blender.exe"
                                if exe_path.exists():
                                    candidates.append((f"Blender {version}", str(exe_path)))
                            except: pass
                    i += 1
                except OSError: break
    except: pass

    common_roots = [
        Path(os.environ.get("ProgramW6432", "C:\\Program Files")),
        Path(os.environ.get("ProgramFiles", "C:\\Program Files")),
        Path(os.environ["LOCALAPPDATA"]) / "Programs",
        Path("D:/Program Files"), Path("E:/Program Files"), Path("F:/Program Files"),
        Path("G:/Program Files"), Path("H:/Program Files"),
    ]
    for root in common_roots:
        blender_dir = root / "Blender Foundation"
        if blender_dir.exists():
            for version_dir in blender_dir.iterdir():
                if version_dir.is_dir():
                    exe = version_dir / "blender.exe"
                    if exe.exists():
                        candidates.append((f"Blender {version_dir.name}", str(exe)))

    seen, unique = set(), []
    for name, path in candidates:
        if path not in seen:
            seen.add(path)
            unique.append((name, path))

    def sort_key(item):
        name = item[0]
        return (0, name) if "4.2" in name else ((1, name) if "4." in name else (2, name))
    unique.sort(key=sort_key)
    return unique

class BlenderSelectorDialog:
    def __init__(self, parent, installations: List[Tuple[str, str]]):
        self.parent, self.installations, self.result = parent, installations, None
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("【选择使用 Blender 的版本，建议使用 4.2】")
        self.dialog.transient(parent)
        self.dialog.grab_set()
        self.dialog.focus_set()
        self.var = tk.StringVar(value="")
        tk.Label(self.dialog, text="请选择要使用的 Blender 版本：", font=("Arial", 10, "bold")).pack(pady=10)

        frame = tk.Frame(self.dialog)
        frame.pack(fill="both", expand=True, padx=20, pady=(0, 10))
        canvas = tk.Canvas(frame)
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)
        scrollable_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        default_42_path = ""
        for name, path in installations:
            if "4.2" in name and not default_42_path:
                default_42_path = path
        if default_42_path:
            self.var.set(default_42_path)

        for name, path in installations:
            tk.Radiobutton(scrollable_frame, text=f"{name} — {path}", variable=self.var, value=path, anchor="w", justify="left").pack(fill="x", pady=2)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        btn_frame = tk.Frame(self.dialog)
        btn_frame.pack(pady=(0, 10))
        tk.Button(btn_frame, text="确认", command=self.on_confirm, width=10).pack(side="left", padx=5)
        tk.Button(btn_frame, text="取消", command=self.on_cancel, width=10).pack(side="left", padx=5)
        self.dialog.protocol("WM_DELETE_WINDOW", self.on_cancel)
        self.dialog.after(100, lambda: self._center())

    def _center(self):
        if self.dialog.winfo_exists():
            center_window(self.dialog, 600, 400)

    def on_confirm(self):
        self.result = self.var.get()
        if not self.result:
            messagebox.showwarning("警告", "请至少选择一个 Blender 版本。")
            return
        self.dialog.destroy()

    def on_cancel(self):
        self.result = None
        self.dialog.destroy()

    def show(self):
        self.parent.wait_window(self.dialog)
        return self.result

class BakeSettingsTab:
    def __init__(self, parent):
        self.parent = parent
        ensure_default_config()
        self.config = configparser.ConfigParser()
        self.config.read(CONFIG_FILE, encoding='utf-8')
        self.main_frame = tk.Frame(parent)
        self.main_frame.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(self.main_frame, highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self.main_frame, orient="vertical", command=self.canvas.yview)
        self.scrollable_frame = tk.Frame(self.canvas)
        self.scrollable_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas_window = self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True, padx=5, pady=5)
        self.scrollbar.pack(side="right", fill="y")
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.create_ui()
    
    def _on_canvas_configure(self, event):
        if self.scrollable_frame.winfo_exists():
            self.canvas.itemconfig(self.canvas_window, width=event.width - 5)
    
    def _on_mousewheel(self, event):
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
    
    def create_ui(self):
        frame = self.scrollable_frame
        
        global_frame = tk.LabelFrame(frame, text="全局参数", font=("Arial", 12, "bold"), padx=20, pady=20, labelanchor='n')
        global_frame.pack(fill="x", padx=10, pady=10)
        global_frame.columnconfigure(0, weight=0, minsize=120)
        global_frame.columnconfigure(1, weight=1, minsize=100)
        
        tk.Label(global_frame, text="全局分辨率:", font=("Arial", 10), anchor='w').grid(row=0, column=0, sticky='w', pady=(0, 15))
        resolution_frame = tk.Frame(global_frame)
        resolution_frame.grid(row=0, column=1, sticky='ew', pady=(0, 15))
        resolution_frame.columnconfigure(0, weight=1)
        resolution_frame.columnconfigure(1, weight=0)
        self.resolution_var = tk.StringVar()
        self.resolution_combo = ttk.Combobox(resolution_frame, textvariable=self.resolution_var, values=["256", "512", "1024", "2048", "4096", "8192"], state="readonly")
        self.resolution_combo.grid(row=0, column=0, sticky='ew', padx=(0, 10))
        ToolTip(self.resolution_combo, "烘焙贴图的分辨率（像素）。建议值：2048")
        ttk.Button(resolution_frame, text="全局应用", command=self.apply_global_resolution, width=10).grid(row=0, column=1)
        ToolTip(resolution_frame.winfo_children()[-1], "将全局分辨率应用到所有贴图（混合贴图除外）")
        
        tk.Label(global_frame, text="笼外扩距离:", font=("Arial", 10), anchor='w').grid(row=1, column=0, sticky='w', pady=(0, 15))
        self.cage_var = tk.StringVar()
        self.cage_entry = ttk.Entry(global_frame, textvariable=self.cage_var)
        self.cage_entry.grid(row=1, column=1, sticky='ew', pady=(0, 15))
        ToolTip(self.cage_entry, "手动笼外扩（米）。关闭「自动笼外扩」时生效。过大易打穿薄壁导致碎裂。建议默认：0.005")

        tk.Label(global_frame, text="自动笼外扩:", font=("Arial", 10), anchor='w').grid(row=2, column=0, sticky='w', pady=(0, 15))
        self.auto_cage_var = tk.BooleanVar(value=True)
        self.auto_cage_check = tk.Checkbutton(global_frame, variable=self.auto_cage_var, command=self.toggle_auto_cage)
        self.auto_cage_check.grid(row=2, column=1, sticky='w', pady=(0, 15))
        ToolTip(self.auto_cage_check, "按包围盒自动估算笼外扩（约 max边×0.5%，并限制不超过 min边×15%），避免打穿薄壁。建议启用")

        tk.Label(global_frame, text="烘焙前对齐高低模:", font=("Arial", 10), anchor='w').grid(row=3, column=0, sticky='w', pady=(0, 15))
        self.align_var = tk.BooleanVar(value=True)
        self.align_check = tk.Checkbutton(global_frame, variable=self.align_var)
        self.align_check.grid(row=3, column=1, sticky='w', pady=(0, 15))
        ToolTip(self.align_check, "Selected-to-Active 需高低模重合。导入 FBX/OBJ 后建议开启对齐")

        tk.Label(global_frame, text="启用自适应采样:", font=("Arial", 10), anchor='w').grid(row=4, column=0, sticky='w', pady=(0, 15))
        self.adaptive_var = tk.BooleanVar()
        self.adaptive_check = tk.Checkbutton(global_frame, variable=self.adaptive_var, command=self.toggle_adaptive_sampling)
        self.adaptive_check.grid(row=4, column=1, sticky='w', pady=(0, 15))
        ToolTip(self.adaptive_check, "智能分配采样，提高效率。建议启用")

        tk.Label(global_frame, text="自适应阈值:", font=("Arial", 10), anchor='w').grid(row=5, column=0, sticky='w', pady=(0, 15))
        self.threshold_var = tk.StringVar()
        self.threshold_entry = ttk.Entry(global_frame, textvariable=self.threshold_var)
        self.threshold_entry.grid(row=5, column=1, sticky='ew', pady=(0, 15))
        ToolTip(self.threshold_entry, "自适应采样的噪声阈值（越小越精细）。建议值：0.01，必须≥0")

        ttk.Separator(global_frame, orient='horizontal').grid(row=6, column=0, columnspan=2, sticky='ew', pady=10)

        tk.Label(global_frame, text="自动低模", font=("Arial", 10, "bold"), anchor='w').grid(row=7, column=0, columnspan=2, sticky='w', pady=(0, 10))

        tk.Label(global_frame, text="细分级别:", font=("Arial", 10), anchor='w').grid(row=8, column=0, sticky='w', pady=(0, 15))
        self.remesh_level_var = tk.StringVar(value="7")
        self.remesh_level_combo = ttk.Combobox(
            global_frame, textvariable=self.remesh_level_var,
            values=["4", "5", "6", "7", "8", "9", "10"], state="readonly"
        )
        self.remesh_level_combo.grid(row=8, column=1, sticky='ew', pady=(0, 15))
        ToolTip(self.remesh_level_combo, "Remesh（Sharp）八叉树深度。越大越密。默认：7")

        tk.Label(global_frame, text="合并角度:", font=("Arial", 10), anchor='w').grid(row=9, column=0, sticky='w', pady=(0, 0))
        self.merge_angle_var = tk.StringVar(value="30")
        self.merge_angle_entry = ttk.Entry(global_frame, textvariable=self.merge_angle_var)
        self.merge_angle_entry.grid(row=9, column=1, sticky='ew', pady=(0, 0))
        self.merge_angle_entry.bind("<FocusOut>", self._on_merge_angle_focus_out)
        self.merge_angle_entry.bind("<Return>", self._on_merge_angle_focus_out)
        ToolTip(self.merge_angle_entry, "Decimate 平面溶解角度限制（度）。过大易跨硬边。默认：30，范围 2~45")
        
        ttk.Separator(frame, orient='horizontal').pack(fill='x', padx=10, pady=20)
        
        texture_frame = tk.LabelFrame(frame, text="贴图参数", font=("Arial", 12, "bold"), padx=20, pady=20, labelanchor='n')
        texture_frame.pack(fill="x", padx=10, pady=10)
        texture_frame.columnconfigure(0, weight=0, minsize=120)
        texture_frame.columnconfigure(1, weight=1, minsize=120)
        texture_frame.columnconfigure(2, weight=1, minsize=120)
        
        tk.Label(texture_frame, text="贴图类型", font=("Arial", 10, "bold")).grid(row=0, column=0, padx=(0, 20), pady=5, sticky="w")
        tk.Label(texture_frame, text="分辨率", font=("Arial", 10, "bold")).grid(row=0, column=1, padx=(0, 20), pady=5, sticky="w")
        tk.Label(texture_frame, text="贴图后缀", font=("Arial", 10, "bold")).grid(row=0, column=2, padx=(0, 20), pady=5, sticky="w")
        
        self.map_configs = [
            ("基础色贴图", "color", "Albedo"),
            ("法线贴图", "normal", "Normal"),
            ("金属度贴图", "metal", "Metallic"),
            ("粗糙度贴图", "rough", "Roughness"),
            ("AO贴图", "ao", "ao")
        ]
        
        for i, (label, prefix, default_suffix) in enumerate(self.map_configs):
            tk.Label(texture_frame, text=label, font=("Arial", 10)).grid(row=i+1, column=0, padx=(0, 20), pady=8, sticky="w")
            
            res_var = tk.StringVar()
            res_combo = ttk.Combobox(texture_frame, textvariable=res_var, values=["继承全局", "256", "512", "1024", "2048", "4096", "8192"], state="readonly")
            res_combo.grid(row=i+1, column=1, padx=(0, 20), pady=8, sticky="ew")
            ToolTip(res_combo, f"{label}分辨率。继承全局则使用全局分辨率")
            
            suffix_var = tk.StringVar()
            suffix_entry = ttk.Entry(texture_frame, textvariable=suffix_var)
            suffix_entry.grid(row=i+1, column=2, padx=(0, 20), pady=8, sticky="ew")
            ToolTip(suffix_entry, f"{label}文件名后缀。默认：{default_suffix}")
            
            setattr(self, f"{prefix}_res_var", res_var)
            setattr(self, f"{prefix}_combo", res_combo)
            setattr(self, f"{prefix}_suffix_var", suffix_var)
            setattr(self, f"{prefix}_suffix_entry", suffix_entry)
            
            if prefix in ["metal", "rough", "ao"]:
                res_combo.bind("<<ComboboxSelected>>", self.update_composite_resolution)
        
        tk.Label(texture_frame, text="混合贴图", font=("Arial", 10)).grid(row=6, column=0, padx=(0, 20), pady=8, sticky="w")
        self.composite_res_var = tk.StringVar()
        self.composite_combo = ttk.Combobox(texture_frame, textvariable=self.composite_res_var, values=["自动计算"], state="disabled")
        self.composite_combo.grid(row=6, column=1, padx=(0, 20), pady=8, sticky="ew")
        ToolTip(self.composite_combo, "混合贴图分辨率。基于金属度、粗糙度、AO贴图分辨率自动计算取大值")
        self.composite_suffix_var = tk.StringVar()
        self.composite_suffix_entry = ttk.Entry(texture_frame, textvariable=self.composite_suffix_var)
        self.composite_suffix_entry.grid(row=6, column=2, padx=(0, 20), pady=8, sticky="ew")
        ToolTip(self.composite_suffix_entry, "混合贴图文件名后缀。默认：aoRM")
        
        self.load_config()
        self.bind_save_events()
    
    def load_config(self):
        try:
            if 'bake_global' in self.config:
                global_sec = self.config['bake_global']
                if 'resolution' in global_sec and global_sec['resolution']:
                    self.resolution_var.set(global_sec['resolution'])
                else:
                    self.resolution_var.set('2048')
                if 'cage_extrusion' in global_sec and global_sec['cage_extrusion']:
                    self.cage_var.set(global_sec['cage_extrusion'])
                else:
                    self.cage_var.set('0.005')
                if 'auto_cage' in global_sec:
                    self.auto_cage_var.set(global_sec.getboolean('auto_cage', fallback=True))
                else:
                    self.auto_cage_var.set(True)
                if 'align_objects' in global_sec:
                    self.align_var.set(global_sec.getboolean('align_objects', fallback=True))
                else:
                    self.align_var.set(True)
                if 'use_adaptive_sampling' in global_sec:
                    adaptive_enabled = global_sec['use_adaptive_sampling'].lower() == 'true'
                    self.adaptive_var.set(adaptive_enabled)
                else:
                    self.adaptive_var.set(True)
                if 'adaptive_threshold' in global_sec and global_sec['adaptive_threshold']:
                    self.threshold_var.set(global_sec['adaptive_threshold'])
                else:
                    self.threshold_var.set('0.01')
                if 'remesh_level' in global_sec and global_sec['remesh_level']:
                    self.remesh_level_var.set(global_sec['remesh_level'])
                else:
                    self.remesh_level_var.set('7')
                if 'merge_angle' in global_sec and global_sec['merge_angle']:
                    self.merge_angle_var.set(global_sec['merge_angle'])
                else:
                    self.merge_angle_var.set('30')
                self.toggle_auto_cage()
            
            section_map = {
                '基础色贴图': ('map_基础色', 'Albedo'),
                '法线贴图': ('map_法线', 'Normal'),
                '金属度贴图': ('map_金属度', 'Metallic'),
                '粗糙度贴图': ('map_粗糙度', 'Roughness'),
                'AO贴图': ('map_AO', 'ao')
            }
            
            for label, prefix, default_suffix in self.map_configs:
                res_var = getattr(self, f"{prefix}_res_var")
                suffix_var = getattr(self, f"{prefix}_suffix_var")
                
                section_name = section_map.get(label, (f'map_{label.replace("贴图", "")}', default_suffix))[0]
                actual_default_suffix = section_map.get(label, (f'map_{label.replace("贴图", "")}', default_suffix))[1]
                
                if section_name in self.config:
                    if 'resolution' in self.config[section_name] and self.config[section_name]['resolution']:
                        res = self.config[section_name]['resolution']
                        res_var.set(res if res.isdigit() else "继承全局")
                    else:
                        res_var.set("继承全局")
                    if 'suffix' in self.config[section_name] and self.config[section_name]['suffix']:
                        suffix_var.set(self.config[section_name]['suffix'])
                    else:
                        suffix_var.set(actual_default_suffix)
                else:
                    res_var.set("继承全局")
                    suffix_var.set(actual_default_suffix)
            
            self.composite_suffix_var.set('aoRM')
            self.update_composite_resolution()
            self.toggle_adaptive_threshold()
        except Exception as e:
            print(f"加载配置时出错: {e}")
    
    def bind_save_events(self):
        # 数值输入框不要在每次按键时回写 StringVar（会打断正在输入的多位数）
        vars_to_save = [
            self.resolution_var, self.cage_var,
            self.auto_cage_var, self.align_var,
            self.adaptive_var, self.threshold_var,
            self.remesh_level_var,
        ]
        for var in vars_to_save:
            var.trace('w', lambda *args: self.save_config())

        # 合并角度：仅延迟保存原始文本，失焦时再夹紧
        self.merge_angle_var.trace('w', lambda *args: self._schedule_save_merge_angle())

        for label, prefix, _ in self.map_configs:
            getattr(self, f"{prefix}_res_var").trace('w', lambda *args: self.save_config())
            getattr(self, f"{prefix}_suffix_var").trace('w', lambda *args: self.save_config())
        self.composite_suffix_var.trace('w', lambda *args: self.save_config())

    def _schedule_save_merge_angle(self):
        """输入过程中只保存合法完整数值，不做夹紧回写。"""
        try:
            if getattr(self, "_merge_angle_save_job", None):
                self.main_frame.after_cancel(self._merge_angle_save_job)
        except Exception:
            pass
        try:
            self._merge_angle_save_job = self.main_frame.after(400, self._save_merge_angle_raw)
        except Exception:
            self._save_merge_angle_raw()

    def _save_merge_angle_raw(self):
        self._merge_angle_save_job = None
        try:
            text = (self.merge_angle_var.get() or "").strip()
            if not text:
                return
            # 允许输入中的中间态（如 "3."），仅完整可解析时写入 config
            ang = float(text)
            if ang != ang:  # NaN
                return
            self.config['bake_global']['merge_angle'] = text
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                self.config.write(f)
        except Exception:
            pass

    def _clamp_merge_angle(self, write_back=True):
        """失焦/开跑前夹紧到 [2, 45]，默认 30。"""
        raw = (self.merge_angle_var.get() or "").strip()
        try:
            ang = float(raw) if raw else 30.0
        except Exception:
            ang = 30.0
        ang = max(2.0, min(45.0, ang))
        text = str(int(ang)) if float(ang) == int(ang) else str(ang)
        if write_back and self.merge_angle_var.get() != text:
            # 暂时断开，避免 set 触发递归
            self.merge_angle_var.set(text)
        self.config['bake_global']['merge_angle'] = text
        return ang

    def _on_merge_angle_focus_out(self, event=None):
        self._clamp_merge_angle(write_back=True)
        try:
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                self.config.write(f)
        except Exception:
            pass

    def save_config(self):
        try:
            if 'bake_global' not in self.config:
                self.config['bake_global'] = {}
            resolution = self.resolution_var.get()
            if resolution:
                self.config['bake_global']['resolution'] = resolution
            else:
                self.config['bake_global']['resolution'] = '2048'
            
            cage = self.cage_var.get()
            if cage:
                # 输入中允许中间态，完整数字才写入；勿回写 Entry
                try:
                    float(cage)
                    self.config['bake_global']['cage_extrusion'] = cage
                except Exception:
                    pass
            else:
                self.config['bake_global']['cage_extrusion'] = '0.005'

            self.config['bake_global']['auto_cage'] = str(self.auto_cage_var.get())
            self.config['bake_global']['align_objects'] = str(self.align_var.get())
            self.config['bake_global']['margin'] = self.config['bake_global'].get('margin', '8')
            self.config['bake_global']['remesh_level'] = self.remesh_level_var.get() or '7'
            # 合并角度不在此处夹紧回写（见 _clamp_merge_angle）
            try:
                raw_ang = (self.merge_angle_var.get() or "").strip()
                if raw_ang:
                    float(raw_ang)
                    self.config['bake_global']['merge_angle'] = raw_ang
            except Exception:
                pass
            if 'merge_angle' not in self.config['bake_global']:
                self.config['bake_global']['merge_angle'] = '30'

            self.config['bake_global']['use_adaptive_sampling'] = str(self.adaptive_var.get())
            
            threshold = self.threshold_var.get()
            if threshold:
                try:
                    # 仅校验可解析，不回写控件（避免打断 "0.0" 输入）
                    float(threshold)
                    if float(threshold) >= 0.0:
                        self.config['bake_global']['adaptive_threshold'] = threshold
                except Exception:
                    pass
            else:
                self.config['bake_global']['adaptive_threshold'] = '0.01'
            
            section_map = {
                '基础色贴图': ('map_基础色', 'Albedo'),
                '法线贴图': ('map_法线', 'Normal'),
                '金属度贴图': ('map_金属度', 'Metallic'),
                '粗糙度贴图': ('map_粗糙度', 'Roughness'),
                'AO贴图': ('map_AO', 'ao')
            }
            
            for label, prefix, _ in self.map_configs:
                section_name = section_map.get(label, (f'map_{label.replace("贴图", "")}', ''))[0]
                actual_default_suffix = section_map.get(label, (f'map_{label.replace("贴图", "")}', ''))[1]
                
                if section_name not in self.config:
                    self.config[section_name] = {}
                
                res_var = getattr(self, f"{prefix}_res_var")
                res = res_var.get()
                if res == "继承全局" or not res:
                    if 'resolution' in self.config[section_name]:
                        del self.config[section_name]['resolution']
                else:
                    self.config[section_name]['resolution'] = res
                
                suffix_var = getattr(self, f"{prefix}_suffix_var")
                suffix = suffix_var.get()
                if suffix:
                    self.config[section_name]['suffix'] = suffix
                else:
                    self.config[section_name]['suffix'] = actual_default_suffix
            
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                self.config.write(f)
        except Exception as e:
            print(f"保存配置时出错: {e}")
    
    def toggle_adaptive_sampling(self):
        self.toggle_adaptive_threshold()

    def toggle_auto_cage(self):
        """自动笼开启时禁用手动笼外扩输入。"""
        try:
            if self.auto_cage_var.get():
                self.cage_entry.config(state="disabled")
            else:
                self.cage_entry.config(state="normal")
        except Exception:
            pass
        self.save_config()

    def toggle_adaptive_threshold(self):
        if self.adaptive_var.get():
            self.threshold_entry.config(state="normal")
        else:
            self.threshold_entry.config(state="disabled")
        self.save_config()
    
    def apply_global_resolution(self):
        global_res = self.resolution_var.get()
        for label, prefix, _ in self.map_configs:
            getattr(self, f"{prefix}_res_var").set(global_res)
        self.update_composite_resolution()
        messagebox.showinfo("提示", f"已将全局分辨率 {global_res} 应用到所有贴图")
    
    def update_composite_resolution(self, event=None):
        resolutions = []
        for var, default in [(self.metal_res_var, "2048"), (self.rough_res_var, "2048"), (self.ao_res_var, "2048")]:
            res = var.get()
            if res == "继承全局":
                global_res = self.resolution_var.get()
                if global_res and global_res.isdigit():
                    resolutions.append(int(global_res))
                else:
                    resolutions.append(int(default))
            elif res.isdigit():
                resolutions.append(int(res))
            else:
                resolutions.append(int(default))
        
        if resolutions:
            self.composite_res_var.set(str(max(resolutions)))
    
    def pack(self, **kwargs):
        self.main_frame.pack(**kwargs)

class SettingsTab:
    def __init__(self, parent, app):
        self.parent = parent
        self.app = app
        self.main_frame = tk.Frame(parent)
        # 不要直接pack main_frame，因为它会被notebook.add()管理
        self.create_ui()
    
    def create_ui(self):
        frame = self.main_frame
        frame.pack(fill="both", expand=True)  # 确保main_frame被正确pack
        
        blender_frame = tk.LabelFrame(frame, text="Blender 设置", font=("Arial", 12, "bold"), padx=20, pady=20, labelanchor='n')
        blender_frame.pack(fill="x", padx=10, pady=10)
        
        # 使用grid布局的框架需要先配置行列权重
        blender_frame.grid_columnconfigure(0, weight=0, minsize=80)
        blender_frame.grid_columnconfigure(1, weight=0, minsize=50)
        blender_frame.grid_columnconfigure(2, weight=1, minsize=100)
        blender_frame.grid_columnconfigure(3, weight=0, minsize=80)
        
        tk.Label(blender_frame, text="Blender:", font=("Arial", 10), anchor='w').grid(row=0, column=0, sticky='w', padx=(0, 5), pady=5)
        
        # 在SettingsTab中创建Blender相关UI元素
        self.app.blender_version_combo = ttk.Combobox(blender_frame, values=[], state="readonly", width=5)
        self.app.blender_version_combo.grid(row=0, column=1, sticky='w', padx=(0, 5), pady=5)
        
        self.app.blender_path_var = tk.StringVar()
        self.app.blender_path_entry = tk.Entry(blender_frame, textvariable=self.app.blender_path_var, state='readonly', relief='sunken')
        self.app.blender_path_entry.grid(row=0, column=2, sticky='ew', padx=(0, 5), pady=5)
        
        tk.Button(blender_frame, text="浏览", command=self.app.browse_blender).grid(row=0, column=3, sticky='e', padx=(0, 0), pady=5)
        
        # 添加作者信息到设置标签页底部
        author_frame = tk.Frame(frame)
        author_frame.pack(side='bottom', fill='x', padx=10, pady=20)
        author_label = tk.Label(author_frame, text="作者：晦冥", font=("Arial", 10, "italic"), fg="#666666", anchor='center')
        author_label.pack(fill='x')

class BakeLauncher:
    def __init__(self, root):
        self.root = root
        self.blender_exe_path = ""
        self.blender_versions = []
        self.version_to_path = {}
        self.initialized = False
        self._resize_timer = None
        
        root.title("Blender 自动化烘焙工具 2.3")
        root.geometry("900x750")
        root.minsize(800, 680)  # 进一步减小最小宽度，让窗口可以缩到更窄的效果
        
        # 配置一级标签样式：放大5%
        style = ttk.Style()
        
        # 创建自定义样式，只应用于一级标签
        style.configure("LargeNotebook.TNotebook.Tab", 
                       font=("Arial", 10, "bold"),  # 字体放大5%
                       padding=(9, 4))  # 内边距放大5%，使标签整体放大
        
        # 应用自定义样式到一级notebook
        self.notebook = ttk.Notebook(root, style="LargeNotebook.TNotebook")
        self.notebook.pack(fill="both", expand=True, padx=5, pady=5)
        
        self.main_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.main_tab, text="主界面")
        
        self.settings_tab = BakeSettingsTab(self.notebook)
        self.notebook.add(self.settings_tab.main_frame, text="烘焙参数")
        
        self.config_tab = SettingsTab(self.notebook, self)
        self.notebook.add(self.config_tab.main_frame, text="设置")
        
        self.setup_main_tab()
        
        try:
            root.after(100, self.delayed_init)
        except Exception as e:
            print(f"初始化失败: {e}")
            traceback.print_exc()
        
        root.protocol("WM_DELETE_WINDOW", self.on_closing)

    def setup_main_tab(self):
        root = self.main_tab
        
        # 配置主界面的行列权重，确保section2能垂直填充空间
        root.rowconfigure(0, weight=0)  # section1固定高度
        root.rowconfigure(1, weight=1)  # section2填充剩余垂直空间
        root.rowconfigure(2, weight=0, minsize=25)  # 按钮行固定高度
        root.columnconfigure(0, weight=1)
        
        # 第一个板块：文件和输出设置（使用notebook实现标签页）
        section1 = tk.LabelFrame(root, borderwidth=2, relief='groove')
        section1.grid(row=0, column=0, sticky='ew', padx=10, pady=5)  # 减小section1的上下边距到5像素
        
        # 第二个板块：进度和日志
        section2 = tk.LabelFrame(root, borderwidth=2, relief='groove')
        section2.grid(row=1, column=0, sticky='nsew', padx=10, pady=(0, 2))  # 允许垂直填充空间，进一步减小section2的下边距到2像素
        
        # 输出设置框架
        output_frame = tk.Frame(root)
        output_frame.grid(row=2, column=0, sticky='ew', padx=10, pady=(2, 1))
        output_frame.columnconfigure(0, weight=1)  # 输出设置占大部分空间
        output_frame.columnconfigure(1, weight=0)  # 按钮占固定空间
        
        # 输出设置内容
        format_frame = tk.Frame(output_frame)
        format_frame.grid(row=0, column=0, sticky='w')
        tk.Label(format_frame, text="输出格式:", font=("Arial", 9)).pack(side='left', padx=(0, 5))
        self.output_glb_var = tk.BooleanVar(value=True)
        self.output_fbx_var = tk.BooleanVar(value=False)
        self.output_obj_var = tk.BooleanVar(value=False)
        tk.Checkbutton(format_frame, text="GLB", variable=self.output_glb_var, font=("Arial", 9)).pack(side='left', padx=(0, 10))
        tk.Checkbutton(format_frame, text="FBX", variable=self.output_fbx_var, font=("Arial", 9)).pack(side='left', padx=(0, 10))
        tk.Checkbutton(format_frame, text="OBJ", variable=self.output_obj_var, font=("Arial", 9)).pack(side='left', padx=(0, 10))
        tk.Label(format_frame, text="保留烘焙贴图:", font=("Arial", 9)).pack(side='left', padx=(20, 0))
        self.save_temp_images_var = tk.BooleanVar(value=True)
        save_temp_checkbox = tk.Checkbutton(format_frame, text="", variable=self.save_temp_images_var, font=("Arial", 9), command=self.on_save_temp_changed)
        save_temp_checkbox.pack(side="left")
        
        # 添加保留混合贴图checkbox
        tk.Label(format_frame, text="保留混合贴图:", font=("Arial", 9)).pack(side='left', padx=(20, 0))
        self.save_composite_var = tk.BooleanVar(value=True)
        self.save_composite_checkbox = tk.Checkbutton(format_frame, text="", variable=self.save_composite_var, font=("Arial", 9))
        self.save_composite_checkbox.pack(side="left")
        
        # 添加保留拆分贴图checkbox
        tk.Label(format_frame, text="保留拆分贴图:", font=("Arial", 9)).pack(side='left', padx=(20, 0))
        self.save_separate_var = tk.BooleanVar(value=False)
        self.save_separate_checkbox = tk.Checkbutton(format_frame, text="", variable=self.save_separate_var, font=("Arial", 9))
        self.save_separate_checkbox.pack(side="left")
        
        # 初始化checkbox状态
        self.on_save_temp_changed()
        
        # 动作按钮：单文件仅高模→自动/烘培低模；高低模齐全→烘培材质
        btn_frame = tk.Frame(output_frame)
        btn_frame.grid(row=0, column=1, sticky='e', padx=10)
        self.auto_low_btn = tk.Button(btn_frame, text="自动低模", command=self.start_auto_low, width=10, height=1, bg="#f0f0f0")
        self.auto_low_btn.pack(side='left', padx=(0, 6))
        self.bake_low_btn = tk.Button(btn_frame, text="烘培低模", command=self.start_bake_low, width=10, height=1, bg="#f0f0f0")
        self.bake_low_btn.pack(side='left', padx=(0, 6))
        self.bake_btn = tk.Button(btn_frame, text="烘培材质", command=self.start_bake, width=10, height=1, bg="#f0f0f0")
        self.bake_btn.pack(side='left')
        
        # 创建notebook
        self.file_notebook = ttk.Notebook(section1)
        self.file_notebook.pack(fill="both", expand=True, padx=5, pady=5)
        
        # 初始化烘焙状态和当前标签页
        self.is_baking = False
        self._current_tab = None
        
        # 绑定标签切换事件，用于在烘焙过程中阻止切换
        self.file_notebook.bind("<<NotebookTabChanged>>", self.on_tab_changed)
        
        # 初始化日志文本框变量
        self.log_text = None
        
        # 添加窗口大小变化事件，动态调整高度比例
        def on_window_resize(event=None):
            try:
                # 获取主窗口高度
                window_height = self.root.winfo_height()
                if window_height < 100:  # 防止窗口未完全初始化
                    return
                
                # 减去标题栏和边距，计算可用高度
                available_height = window_height - 120  # 120是标题栏、边距和按钮高度总和
                
                # 计算section1和section2的高度
                # 不再减去固定的按钮高度和边距，让root自动调整
                section1_height = 170  # 上方板块固定高度200像素
                if available_height > section1_height + 100:  # 确保下方板块至少有100像素高度
                    section2_height = available_height - section1_height  # 下方板块填充剩余空间
                else:
                    section2_height = 100  # 确保下方板块至少有100像素高度
                
                # 设置高度
                section1.config(height=section1_height)
                section2.config(height=section2_height)
                
                # 禁止section1和section2自动调整大小
                section1.grid_propagate(False)
                section2.grid_propagate(False)
                
                # 不再设置root的固定高度，让它自动调整，这样按钮下方就不会有多余的空白
                # 允许root自动调整大小，适应所有元素
                root.grid_propagate(True)
                
                # 初始化或更新进度和日志相关UI元素
                if not self.main_progress or not self.main_progress.frame.winfo_exists():
                    # 清空section2中的现有元素
                    for widget in section2.winfo_children():
                        widget.destroy()
                    
                    # 配置section2的行列权重
                    section2.rowconfigure(2, weight=1)
                    section2.columnconfigure(2, weight=1)
                    
                    # 总进度
                    tk.Label(section2, text="总进度:").grid(row=0, column=0, sticky='w', padx=10, pady=5)
                    self.main_progress = SmoothProgressBarWithText(section2, height=25)
                    self.main_progress.frame.grid(row=0, column=1, columnspan=3, sticky='ew', padx=10, pady=5)

                    # 当前步骤
                    tk.Label(section2, text="当前步骤:").grid(row=1, column=0, sticky='w', padx=10, pady=5)
                    self.sub_progress = SmoothProgressBarWithText(section2, height=25)
                    self.sub_progress.frame.grid(row=1, column=1, columnspan=3, sticky='ew', padx=10, pady=5)

                    # 日志文本框
                    self.log_text = tk.Text(section2, height=15, bg="#f0f0f0")
                    self.log_text.grid(row=2, column=0, columnspan=4, sticky='nsew', padx=10, pady=10)
                    
                    # 更新布局
                    section2.update_idletasks()
            except Exception as e:
                print(f"Resize error: {e}")
        
        # 绑定主窗口大小变化事件
        self.root.bind('<Configure>', on_window_resize)
        # 初始设置
        self.root.after(200, on_window_resize)
        
        # 单文件标签页
        self.single_file_tab = ttk.Frame(self.file_notebook)
        self.file_notebook.add(self.single_file_tab, text="单文件")
        self.single_file_tab.columnconfigure(2, weight=1)
        
        tk.Label(self.single_file_tab, text="高模文件:").grid(row=0, column=0, sticky='w', padx=10, pady=5)
        self.high_path = tk.Entry(self.single_file_tab)
        self.high_path.bind("<KeyRelease>", self._on_paths_changed)
        self.high_path.grid(row=0, column=1, columnspan=2, sticky='ew', padx=5, pady=5)
        tk.Button(self.single_file_tab, text="浏览", command=self.browse_high).grid(row=0, column=3, sticky='e', padx=(0, 10), pady=5)

        tk.Label(self.single_file_tab, text="低模文件:").grid(row=1, column=0, sticky='w', padx=10, pady=5)
        self.low_path = tk.Entry(self.single_file_tab)
        self.low_path.bind("<KeyRelease>", self._on_paths_changed)
        self.low_path.grid(row=1, column=1, columnspan=2, sticky='ew', padx=5, pady=5)
        tk.Button(self.single_file_tab, text="浏览", command=self.browse_low).grid(row=1, column=3, sticky='e', padx=(0, 10), pady=5)

        tk.Label(self.single_file_tab, text="输出文件:").grid(row=2, column=0, sticky='w', padx=10, pady=5)
        self.output_path = tk.Entry(self.single_file_tab)
        self.output_path.grid(row=2, column=1, columnspan=2, sticky='ew', padx=5, pady=5)
        tk.Button(self.single_file_tab, text="浏览", command=self.browse_output).grid(row=2, column=3, sticky='e', padx=(0, 10), pady=5)
        # 初始按路径禁用/启用动作按钮
        self.root.after(0, self._refresh_action_buttons)
        
        # 批处理标签页
        self.batch_tab = ttk.Frame(self.file_notebook)
        self.file_notebook.add(self.batch_tab, text="批处理")
        
        # 配置批处理标签页的布局：左右两栏
        self.batch_tab.columnconfigure(0, weight=1)  # 左侧设置区域
        self.batch_tab.columnconfigure(1, weight=1)  # 右侧结果区域
        self.batch_tab.rowconfigure(0, weight=1)     # 确保行高一致
        
        # 左侧设置区域
        left_frame = tk.Frame(self.batch_tab)
        left_frame.grid(row=0, column=0, sticky='nsew', padx=(10, 5), pady=10)
        
        # 1. 批处理文件夹浏览
        tk.Label(left_frame, text="批处理文件夹:").grid(row=0, column=0, sticky='w', padx=0, pady=10)
        self.batch_folder_var = tk.StringVar()
        self.batch_folder_entry = tk.Entry(left_frame, textvariable=self.batch_folder_var, state='readonly', relief='sunken')
        self.batch_folder_entry.grid(row=0, column=1, sticky='ew', padx=5, pady=10)
        tk.Button(left_frame, text="浏览", command=self.browse_batch_folder).grid(row=0, column=2, sticky='e', padx=(5, 0), pady=10)
        left_frame.columnconfigure(1, weight=1)
        
        # 2. 高模关键词、低模关键词和批量检索按钮横向排列
        keyword_frame = tk.Frame(left_frame)
        keyword_frame.grid(row=1, column=0, columnspan=3, sticky='ew', padx=0, pady=10)
        keyword_frame.columnconfigure(1, weight=1)
        keyword_frame.columnconfigure(3, weight=1)
        
        # 加载批处理配置
        self.load_batch_config()
        
        # 高模关键词
        tk.Label(keyword_frame, text="高模关键词:").grid(row=0, column=0, sticky='w', padx=(0, 5))
        self.high_keywords_var = tk.StringVar(value=self.high_keywords)
        self.high_keywords_entry = tk.Entry(keyword_frame, textvariable=self.high_keywords_var, width=15)
        self.high_keywords_entry.grid(row=0, column=1, sticky='ew', padx=5)
        
        # 低模关键词
        tk.Label(keyword_frame, text="低模关键词:").grid(row=0, column=2, sticky='w', padx=(10, 5))
        self.low_keywords_var = tk.StringVar(value=self.low_keywords)
        self.low_keywords_entry = tk.Entry(keyword_frame, textvariable=self.low_keywords_var, width=15)
        self.low_keywords_entry.grid(row=0, column=3, sticky='ew', padx=5)
        
        # 添加Trace事件，当值变化时保存配置
        self.high_keywords_var.trace('w', lambda *args: self.save_batch_config())
        self.low_keywords_var.trace('w', lambda *args: self.save_batch_config())
        
        # 批量检索按钮
        tk.Button(keyword_frame, text="批量检索", command=self.batch_retrieve, width=12).grid(row=0, column=4, sticky='e', padx=(10, 0))
        
        # 右侧结果展示区 - 自适应高度设计
        result_frame = tk.Frame(self.batch_tab, borderwidth=1, relief='groove')  # 移除LabelFrame，改为普通Frame
        result_frame.grid(row=0, column=1, sticky='nsew', padx=(5, 10), pady=10)  # 允许水平和垂直拉伸
        
        # 移除固定高度和grid_propagate，让框架自适应高度
        
        # 使用Canvas和Scrollbar实现滚动
        self.result_canvas = tk.Canvas(result_frame, bg='white')
        self.result_scrollbar = ttk.Scrollbar(result_frame, orient="vertical", command=self.result_canvas.yview)
        self.result_scrollable_frame = tk.Frame(self.result_canvas, bg='white')
        
        self.result_scrollable_frame.bind(
            "<Configure>",
            lambda e: self.result_canvas.configure(
                scrollregion=self.result_canvas.bbox("all")
            )
        )
        
        self.result_canvas.create_window((0, 0), window=self.result_scrollable_frame, anchor="nw")
        self.result_canvas.configure(yscrollcommand=self.result_scrollbar.set)
        
        self.result_canvas.pack(side="left", fill="both", expand=True, padx=5, pady=5)
        self.result_scrollbar.pack(side="right", fill="y")
        
        # 绑定鼠标滚轮事件
        self.result_canvas.bind_all("<MouseWheel>", self._on_result_mousewheel)
        
        # 初始化变量
        self.identified_pairs = []
        self.unidentified_files = []
        self.pair_checkboxes = []
        
        # 进度和日志相关UI元素在resize事件中初始化
        # 这里只需要初始化变量
        self.main_progress = None
        self.sub_progress = None
        self.log_text = None
    
    def _on_result_mousewheel(self, event):
        """处理结果展示区的鼠标滚轮事件"""
        self.result_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
    
    def on_save_temp_changed(self):
        """处理保留烘焙贴图checkbox状态变化"""
        if self.save_temp_images_var.get():
            # 如果保留烘焙贴图为True，启用并默认勾选保留混合贴图
            self.save_composite_var.set(True)
            self.save_composite_checkbox.config(state="normal")
            self.save_separate_checkbox.config(state="normal")
        else:
            # 如果保留烘焙贴图为False，禁用并取消勾选保留混合贴图和保留拆分贴图
            self.save_composite_var.set(False)
            self.save_separate_var.set(False)
            self.save_composite_checkbox.config(state="disabled")
            self.save_separate_checkbox.config(state="disabled")
    
    def load_batch_config(self):
        """加载批处理配置"""
        ensure_default_config()
        config = configparser.ConfigParser()
        try:
            config.read(CONFIG_FILE, encoding='utf-8')
            if 'batch_process' in config:
                self.high_keywords = config['batch_process'].get('high_keywords', 'h,high')
                self.low_keywords = config['batch_process'].get('low_keywords', 'l,low')
            else:
                self.high_keywords = 'h,high'
                self.low_keywords = 'l,low'
        except:
            self.high_keywords = 'h,high'
            self.low_keywords = 'l,low'
    
    def save_batch_config(self):
        """保存批处理配置"""
        ensure_default_config()
        config = configparser.ConfigParser()
        try:
            config.read(CONFIG_FILE, encoding='utf-8')
            if 'batch_process' not in config:
                config['batch_process'] = {}
            config['batch_process']['high_keywords'] = self.high_keywords_var.get()
            config['batch_process']['low_keywords'] = self.low_keywords_var.get()
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                config.write(f)
        except Exception as e:
            print(f"保存批处理配置时出错: {e}")
    
    def browse_batch_folder(self):
        """浏览批处理文件夹"""
        p = filedialog.askdirectory(title="选择批处理文件夹")
        if p:
            p = os.path.normpath(p)
            self.batch_folder_var.set(p)
            self.log(f"✅ 已选择批处理文件夹: {p}")
    
    def batch_retrieve(self):
        """批量检索高低模文件"""
        batch_folder = self.batch_folder_var.get()
        if not batch_folder:
            # 直接打开文件夹浏览器，减少用户操作步骤
            self.browse_batch_folder()
            # 检查用户是否选择了文件夹
            batch_folder = self.batch_folder_var.get()
            if not batch_folder:
                # 如果用户取消了选择，返回
                return
        
        # 获取关键词
        high_keywords = [k.strip().lower() for k in self.high_keywords_var.get().split(',') if k.strip()]
        low_keywords = [k.strip().lower() for k in self.low_keywords_var.get().split(',') if k.strip()]
        
        # 确保有默认关键词
        if not high_keywords:
            high_keywords = ["h", "high"]
        if not low_keywords:
            low_keywords = ["l", "low"]
        
        # 支持的3D文件后缀
        supported_extensions = [".fbx", ".obj", ".glb"]
        
        # 获取文件夹中的所有3D文件（包括子文件夹）
        all_files = []
        
        # 递归遍历文件夹
        def find_files(directory):
            for root, dirs, files in os.walk(directory):
                for file in files:
                    ext = os.path.splitext(file)[1].lower()
                    if ext in supported_extensions:
                        # 使用完整文件名，便于后续处理
                        all_files.append(file)
        
        find_files(batch_folder)
        
        # 检查是否有文件
        if not all_files:
            self.log(f"⚠️  没有找到任何3D文件！")
            messagebox.showinfo("提示", "没有找到任何3D文件！")
            return
        
        self.log(f"📁 找到 {len(all_files)} 个3D文件")
        
        # 识别高低模对
        self.identified_pairs = []
        self.unidentified_files = []
        
        # 创建一个字典来存储文件信息，包括原始文件名、基础名称和类型
        file_info_list = []
        for file in all_files:
            # 获取文件扩展名
            ext = os.path.splitext(file)[1].lower()
            # 获取文件名（不含扩展名）
            name_without_ext = os.path.splitext(file)[0]
            name_lower = name_without_ext.lower()
            
            # 标记是否为高模或低模
            is_high = False
            is_low = False
            
            # 改进关键词识别：
            # 1. 低模关键词匹配：必须是完整的关键词，前面有分隔符或在末尾
            for keyword in low_keywords:
                # 构建匹配模式：关键词前有分隔符或在开头，关键词后有分隔符或在末尾
                # 例如：_low, -low, .low, low_, low-, low., low
                pattern = r'(?:^|[_\-\. ])' + keyword + r'(?:[_\-\. ]|$)'
                if re.search(pattern, name_lower):
                    is_low = True
                    break
            
            # 只有当不是低模时，才检查是否为高模
            if not is_low:
                # 2. 高模关键词匹配：必须是完整的关键词
                for keyword in high_keywords:
                    pattern = r'(?:^|[_\-\. ])' + keyword + r'(?:[_\-\. ]|$)'
                    if re.search(pattern, name_lower):
                        is_high = True
                        break
                
                # 3. 特殊处理：如果文件名以h开头且没有明确的高低模关键词，也视为高模
                # 但避免处理h作为关键词的情况
                if not is_high and name_lower.startswith('h'):
                    # 检查是否是h_ 或 h- 等前缀形式
                    if len(name_lower) > 1 and name_lower[1] in ['_', '-', '.', ' ']:
                        is_high = True
            
            # 计算基础名称（尝试移除高低模后缀）
            base_name = name_without_ext
            base_name_lower = name_lower
            
            # 改进基础名称提取：
            # 1. 先尝试移除低模后缀
            for keyword in low_keywords:
                pattern = r'(?:[_\-\. ])' + keyword + r'(?:[_\-\. ]|$)'
                match = re.search(pattern, base_name_lower)
                if match:
                    # 找到关键词位置
                    idx = match.start()
                    # 移除从分隔符开始的后缀
                    base_name = base_name[:idx]
                    base_name_lower = base_name_lower[:idx]
                    break
            
            # 2. 再尝试移除高模后缀（如果还有）
            for keyword in high_keywords:
                pattern = r'(?:[_\-\. ])' + keyword + r'(?:[_\-\. ]|$)'
                match = re.search(pattern, base_name_lower)
                if match:
                    idx = match.start()
                    base_name = base_name[:idx]
                    base_name_lower = base_name_lower[:idx]
                    break
            
            # 3. 特殊处理：如果文件名是hitem3d形式（h开头，后面没有分隔符），保留完整名称
            # 确保hitem3d.glb和hitem3d_low.fbx有相同的基础名称
            
            # 如果基础名称为空，使用原始名称
            if not base_name:
                base_name = name_without_ext
                base_name_lower = name_lower
            
            file_info_list.append({
                'original_name': file,
                'name_without_ext': name_without_ext,
                'base_name': base_name,
                'base_name_lower': base_name_lower,
                'is_high': is_high,
                'is_low': is_low,
                'ext': ext
            })
        
        # 按基础名称分组
        base_name_groups = {}
        for file_info in file_info_list:
            base_name = file_info['base_name_lower']
            if base_name not in base_name_groups:
                base_name_groups[base_name] = []
            base_name_groups[base_name].append(file_info)
        
        # 添加调试日志
        self.log(f"📁 找到 {len(all_files)} 个3D文件")
        self.log(f"🔍 关键词：高模={high_keywords}，低模={low_keywords}")
        self.log(f"📊 按基础名称分组：{len(base_name_groups)} 组")
        
        # 显示文件识别结果
        for f in file_info_list:
            self.log(f"   {f['original_name']}: 高模={f['is_high']}, 低模={f['is_low']}, 基础名称='{f['base_name']}'")
        
        # 处理每个基础名称组，匹配高低模
        processed_files = set()
        
        for base_name, files in base_name_groups.items():
            # 找出组内的高模和低模
            high_files = [f for f in files if f['is_high']]
            low_files = [f for f in files if f['is_low']]
            neutral_files = [f for f in files if not f['is_high'] and not f['is_low']]
            
            self.log(f"   组 '{base_name}'：高模={len(high_files)}，低模={len(low_files)}，中性={len(neutral_files)}")
            
            # 配对逻辑：
            # 1. 为每个高模找一个低模
            high_index = 0
            while high_index < len(high_files):
                high = high_files[high_index]
                if high['original_name'] in processed_files:
                    high_index += 1
                    continue
                
                # 找一个未处理的低模
                found_low = None
                for low in low_files:
                    if low['original_name'] not in processed_files:
                        found_low = low
                        break
                
                # 如果没有找到低模，尝试找中性文件
                if not found_low:
                    for neutral in neutral_files:
                        if neutral['original_name'] not in processed_files:
                            found_low = neutral
                            break
                
                if found_low:
                    self.identified_pairs.append((high['original_name'], found_low['original_name']))
                    processed_files.add(high['original_name'])
                    processed_files.add(found_low['original_name'])
                    self.log(f"     ✅ 配对：{high['original_name']} -> {found_low['original_name']}")
                
                high_index += 1
            
            # 2. 处理剩余的低模，找中性文件作为高模
            for low in low_files:
                if low['original_name'] not in processed_files:
                    found_high = None
                    for neutral in neutral_files:
                        if neutral['original_name'] not in processed_files:
                            found_high = neutral
                            break
                    
                    if found_high:
                        self.identified_pairs.append((found_high['original_name'], low['original_name']))
                        processed_files.add(found_high['original_name'])
                        processed_files.add(low['original_name'])
                        self.log(f"     ✅ 配对：{found_high['original_name']} -> {low['original_name']}")
            
            # 3. 处理剩余的中性文件，尝试两两配对
            i = 0
            while i < len(neutral_files) - 1:
                f1 = neutral_files[i]
                f2 = neutral_files[i+1]
                
                if f1['original_name'] not in processed_files and f2['original_name'] not in processed_files:
                    # 规则：glb优先作为高模，否则名称短的作为高模
                    if f1['ext'] == '.glb' and f2['ext'] != '.glb':
                        self.identified_pairs.append((f1['original_name'], f2['original_name']))
                        self.log(f"     ✅ 配对：{f1['original_name']} -> {f2['original_name']}（glb作为高模）")
                    elif f2['ext'] == '.glb' and f1['ext'] != '.glb':
                        self.identified_pairs.append((f2['original_name'], f1['original_name']))
                        self.log(f"     ✅ 配对：{f2['original_name']} -> {f1['original_name']}（glb作为高模）")
                    elif len(f1['name_without_ext']) < len(f2['name_without_ext']):
                        self.identified_pairs.append((f1['original_name'], f2['original_name']))
                        self.log(f"     ✅ 配对：{f1['original_name']} -> {f2['original_name']}（短名称作为高模）")
                    else:
                        self.identified_pairs.append((f2['original_name'], f1['original_name']))
                        self.log(f"     ✅ 配对：{f2['original_name']} -> {f1['original_name']}（短名称作为高模）")
                    
                    processed_files.add(f1['original_name'])
                    processed_files.add(f2['original_name'])
                    i += 2
                else:
                    i += 1
        
        # 处理未配对的文件
        for file in all_files:
            if file not in processed_files:
                self.unidentified_files.append(file)
                self.log(f"⚠️  未配对：{file}")
        
        # 显示配对结果
        self.log(f"✅ 配对完成：识别到 {len(self.identified_pairs)} 对，未识别 {len(self.unidentified_files)} 个文件")
        
        # 显示识别结果
        self.display_batch_results()
    
    def display_batch_results(self):
        """显示批量检索结果"""
        # 清空之前的结果
        for widget in self.result_scrollable_frame.winfo_children():
            widget.destroy()
        
        self.pair_checkboxes = []
        
        current_row = 0
        
        # 写入第一行：识别结果统计信息
        total_pairs = len(self.identified_pairs)
        total_unidentified = len(self.unidentified_files)
        result_text = f"识别结果：共{total_pairs}对高低模，{total_unidentified}个未识别文件"
        tk.Label(self.result_scrollable_frame, text=result_text, font=("Arial", 10, "bold"), bg='white').grid(row=current_row, column=0, sticky='w', padx=10, pady=5, columnspan=3)
        current_row += 1
        
        # 显示识别到的高低模对
        if self.identified_pairs:
            for i, (high_file, low_file) in enumerate(self.identified_pairs):
                frame = tk.Frame(self.result_scrollable_frame, bg='white')
                frame.grid(row=current_row, column=0, sticky='ew', padx=10, pady=2, columnspan=3)
                frame.columnconfigure(1, weight=1)
                
                # Checkbox
                var = tk.BooleanVar(value=True)
                self.pair_checkboxes.append((var, high_file, low_file))
                checkbox = tk.Checkbutton(frame, variable=var, bg='white')
                checkbox.grid(row=0, column=0, sticky='w', padx=5)
                
                # 高低模信息 - 更紧凑的显示格式
                info_label = tk.Label(frame, text=f"{high_file} → {low_file}", bg='white', anchor='w', font=("Arial", 9))
                info_label.grid(row=0, column=1, sticky='w', padx=10)
                current_row += 1
        
        # 显示未识别的文件
        if self.unidentified_files:
            # 添加未识别文件的分隔线或标识
            tk.Label(self.result_scrollable_frame, text="未识别文件：", font=("Arial", 10), bg='white').grid(row=current_row, column=0, sticky='w', padx=10, pady=8, columnspan=3)
            current_row += 1
            
            for i, file in enumerate(self.unidentified_files):
                frame = tk.Frame(self.result_scrollable_frame, bg='white')
                frame.grid(row=current_row, column=0, sticky='ew', padx=10, pady=2, columnspan=3)
                frame.columnconfigure(0, weight=1)
                
                tk.Label(frame, text=f"  {file}", bg='white', anchor='w', font=("Arial", 9)).grid(row=0, column=0, sticky='w', padx=10)
                current_row += 1
        
        # 如果没有结果
        if not self.identified_pairs and not self.unidentified_files:
            tk.Label(self.result_scrollable_frame, text="未找到任何3D文件！", bg='white', fg='red', font=("Arial", 9)).grid(row=current_row, column=0, padx=10, pady=20, columnspan=3)

    def delayed_init(self):
        try:
            self.initialize_app()
            self.setup_ui()
            self.initialized = True
        except Exception as e:
            error_msg = f"初始化失败: {str(e)}\n{traceback.format_exc()}"
            print(error_msg)
            try:
                with open("init_error.log", "w", encoding="utf-8") as f:
                    f.write(error_msg)
            except: pass

    def initialize_app(self) -> bool:
        ensure_default_config()
        self.blender_versions = find_blender_installations()
        saved_path = load_blender_path()

        if saved_path and any(p == saved_path for _, p in self.blender_versions):
            self.blender_exe_path = saved_path
            return True

        if self.blender_versions:
            selector = BlenderSelectorDialog(self.root, self.blender_versions)
            selected = selector.show()
            if selected:
                self.blender_exe_path = selected
                save_blender_path(selected)
                return True
            else:
                self.log("ℹ️ 未选择 Blender 路径。您可以在主界面中手动指定。")
                return False
        else:
            self.log("ℹ️ 未在系统中找到任何 Blender 安装。您可以在主界面中手动指定路径。")
            return False

    def setup_ui(self):
        self.version_to_path.clear()
        version_list = []
        for name, path in self.blender_versions:
            ver = extract_version_from_name(name)
            version_list.append(ver)
            self.version_to_path[ver] = path

        self.blender_version_combo['values'] = version_list

        current_ver = ""
        for ver, path in self.version_to_path.items():
            if path == self.blender_exe_path:
                current_ver = ver
                break

        if current_ver:
            self.blender_version_combo.set(current_ver)
        else:
            self.blender_version_combo.set("")

        self._update_blender_path_display()
        self.blender_version_combo.bind("<<ComboboxSelected>>", self.on_blender_version_selected)

        if not self.blender_exe_path or not Path(self.blender_exe_path).exists():
            self.log("⚠️ 当前 Blender 路径无效或未设置。请使用上方的浏览按钮指定 blender.exe。")

    def _update_blender_path_display(self):
        if not hasattr(self, 'blender_path_var'):
            return
        full = self.blender_exe_path
        if not full:
            self.blender_path_var.set("")
            return
        self.blender_path_var.set(full)

    def on_blender_version_selected(self, event=None):
        ver = self.blender_version_combo.get()
        if ver in self.version_to_path:
            new_path = self.version_to_path[ver]
            self.blender_exe_path = new_path
            save_blender_path(new_path)
            self._update_blender_path_display()
            self.log(f"✅ 已切换到 Blender {ver}")

    def log(self, msg):
        if hasattr(self, 'log_text') and self.log_text.winfo_exists():
            self.log_text.insert(tk.END, msg + "\n")
            self.log_text.see(tk.END)
            self.main_tab.update_idletasks()
        else:
            print(msg)

    def browse_blender(self):
        initial_dir = Path(self.blender_exe_path).parent if self.blender_exe_path else None
        p = filedialog.askopenfilename(title="选择 blender.exe", initialdir=initial_dir, filetypes=[("Executable", "blender.exe")])
        if p:
            p = os.path.normpath(p)
            self.blender_exe_path = p
            save_blender_path(p)

            matched_ver = ""
            for ver, path in self.version_to_path.items():
                if path == p:
                    matched_ver = ver
                    break

            if matched_ver:
                self.blender_version_combo.set(matched_ver)
            else:
                self.blender_version_combo.set("自定义")
            self._update_blender_path_display()
            self.log(f"✅ 手动指定了 Blender 路径: {p}")

    def update_output_path(self, event=None):
        low = self.low_path.get().strip()
        if low:
            p = Path(low)
            out = p.parent / f"{p.stem}_baked"
            self.output_path.delete(0, tk.END)
            self.output_path.insert(0, os.path.normpath(str(out)))

    def _on_paths_changed(self, event=None):
        self.update_output_path()
        self._refresh_action_buttons()

    def _path_exists(self, entry):
        try:
            p = entry.get().strip()
            return bool(p) and Path(p).exists()
        except Exception:
            return False

    def _refresh_action_buttons(self):
        """同步插件逻辑：仅高模→自动/烘培低模；高低模齐全→烘培材质。"""
        if getattr(self, "is_baking", False):
            self._set_action_buttons_state("disabled")
            return

        try:
            tab = self.file_notebook.index(self.file_notebook.select())
        except Exception:
            tab = 0

        has_high = self._path_exists(self.high_path)
        has_low = self._path_exists(self.low_path)

        # 批处理：只允许烘培材质（配对烘焙）
        if tab != 0:
            self.auto_low_btn.config(state="disabled")
            self.bake_low_btn.config(state="disabled")
            self.bake_btn.config(state="normal")
            return

        # 单文件：有低模=双物体；仅高模=单物体
        if has_high and has_low:
            self.auto_low_btn.config(state="disabled")
            self.bake_low_btn.config(state="disabled")
            self.bake_btn.config(state="normal")
        elif has_high and not has_low:
            self.auto_low_btn.config(state="normal")
            self.bake_low_btn.config(state="normal")
            self.bake_btn.config(state="disabled")
        else:
            self.auto_low_btn.config(state="disabled")
            self.bake_low_btn.config(state="disabled")
            self.bake_btn.config(state="disabled")

    def _set_action_buttons_state(self, state):
        if state == "disabled":
            for name in ("bake_btn", "auto_low_btn", "bake_low_btn"):
                btn = getattr(self, name, None)
                try:
                    if btn and btn.winfo_exists():
                        btn.config(state="disabled")
                except Exception:
                    pass
            return
        # normal → 按路径/标签恢复
        self._refresh_action_buttons()

    def browse_high(self):
        p = filedialog.askopenfilename()
        if p:
            self.high_path.delete(0, tk.END)
            self.high_path.insert(0, os.path.normpath(p))
            self._refresh_action_buttons()

    def browse_low(self):
        p = filedialog.askopenfilename()
        if p:
            self.low_path.delete(0, tk.END)
            self.low_path.insert(0, os.path.normpath(p))
            self.update_output_path()
            self._refresh_action_buttons()

    def browse_output(self):
        p = filedialog.asksaveasfilename(defaultextension="", filetypes=[("所有文件", "*.*"), ("GLB文件", "*.glb"), ("FBX文件", "*.fbx"), ("OBJ文件", "*.obj")])
        if p:
            p = os.path.splitext(p)[0]
            self.output_path.delete(0, tk.END)
            self.output_path.insert(0, os.path.normpath(p))

    def parse_line(self, line):
        line = line.strip()
        
        if "[PROGRESS]" in line:
            try:
                val = float(line.split(":")[-1])
                val = min(100.0, max(0.0, val))
                self.main_progress.set_actual(val)
            except: pass
                
        elif "[SUB]" in line:
            try:
                val = float(line.split(":")[-1])
                val = min(100.0, max(0.0, val))
                if val == 0:
                    self.sub_progress.set_direct(0)
                else:
                    self.sub_progress.set_actual(val)
            except: pass
                
        elif "[BAKE]" in line:
            bake_msg = line.replace("[BAKE]", "").strip()
            self.log(bake_msg)
            if "✨ 任务圆满完成" in bake_msg:
                self.main_progress.set_direct(100)
                self.sub_progress.set_direct(100)
                
        elif "Finished glTF 2.0 export" in line:
            self.log("📦 模型导出成功")
            
        elif "TASK_COMPLETE" in line:
            self.log("✅ 任务完成确认")
            self.main_progress.set_direct(100)
            self.sub_progress.set_direct(100)
            
        elif "💥 错误" in line:
            self.log("❌ 发生错误，请检查日志")
            
        elif line.startswith("🚀") or line.startswith("🎨") or line.startswith("🔗") or line.startswith("📦"):
            pass
            
        elif "✅ 完成" in line:
            pass

    def _blender_cmd_base(self):
        blender_path = self.blender_exe_path
        if not Path(blender_path).exists():
            raise RuntimeError("Blender 路径无效，请重新选择。")
        app_dir = Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).parent
        script_path = app_dir / "bake_logic.py"
        if not script_path.exists():
            raise RuntimeError("缺少 bake_logic.py 脚本！")
        # 先把 GUI 参数写入 config，供 Blender 脚本读取 remesh 等
        try:
            self.settings_tab._clamp_merge_angle(write_back=True)
            self.settings_tab.save_config()
        except Exception:
            pass
        startupinfo = None
        if os.name == 'nt':
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 0
        return blender_path, script_path, startupinfo

    def _format_flags(self):
        save_temp_flag = "1" if self.save_temp_images_var.get() else "0"
        save_composite_flag = "1" if self.save_composite_var.get() else "0"
        save_separate_flag = "1" if self.save_separate_var.get() else "0"
        format_glb = "1" if self.output_glb_var.get() else "0"
        format_fbx = "1" if self.output_fbx_var.get() else "0"
        format_obj = "1" if self.output_obj_var.get() else "0"
        format_string = f"{format_glb},{format_fbx},{format_obj}"
        return save_temp_flag, save_composite_flag, save_separate_flag, format_string

    def run_bake_thread(self, high, low, out_base, mode="bake"):
        try:
            blender_path, script_path, startupinfo = self._blender_cmd_base()
            save_temp_flag, save_composite_flag, save_separate_flag, format_string = self._format_flags()

            selected_formats = []
            if self.output_glb_var.get():
                selected_formats.append("GLB")
            if self.output_fbx_var.get():
                selected_formats.append("FBX")
            if self.output_obj_var.get():
                selected_formats.append("OBJ")
            if selected_formats:
                self.log(f"📤 将导出格式: {', '.join(selected_formats)}")
            else:
                self.log("⚠️ 警告：未选择任何输出格式，将使用默认GLB格式")

            if mode == "bake_low":
                low_arg = low if low and Path(low).exists() else "-"
                cmd = [
                    blender_path, "--background", "--python", str(script_path), "--",
                    "bake_low", high, low_arg, out_base,
                    save_temp_flag, save_composite_flag, save_separate_flag, format_string,
                ]
            else:
                cmd = [
                    blender_path, "--background", "--python", str(script_path), "--",
                    "bake", high, low, out_base,
                    save_temp_flag, save_composite_flag, save_separate_flag, format_string,
                ]

            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', startupinfo=startupinfo)

            for line in process.stdout:
                self.parse_line(line)
                if "TASK_COMPLETE" in line:
                    self.main_progress.set_direct(100)
                    self.sub_progress.set_direct(100)

            process.wait()
            if process.returncode == 0:
                self.main_progress.set_direct(100)
                self.sub_progress.set_direct(100)
                self.log("✨ 任务圆满完成！")

                output_dir = Path(out_base).parent
                if output_dir.exists():
                    try:
                        if os.name == 'nt':
                            os.startfile(output_dir)
                        elif os.name == 'posix':
                            subprocess.Popen(['open', output_dir] if sys.platform == 'darwin' else ['xdg-open', output_dir])
                        self.log(f"📁 已打开输出文件夹: {output_dir}")
                    except Exception as e:
                        self.log(f"⚠️ 无法打开输出文件夹: {e}")
            else:
                self.log("❌ 烘焙进程异常结束。")
        except Exception as e:
            self.log(f"系统错误: {e}")
        finally:
            self.is_baking = False
            self._refresh_action_buttons()
            try:
                self.main_progress.set_direct(100)
                self.sub_progress.set_direct(100)
            except: pass

    def run_auto_low_thread(self, high, out_low):
        try:
            blender_path, script_path, startupinfo = self._blender_cmd_base()
            _, _, _, format_string = self._format_flags()
            # 自动低模至少导出一种网格；若全关则默认 FBX
            if format_string == "0,0,0":
                format_string = "0,1,0"
                self.log("⚠️ 未选输出格式，自动低模默认导出 FBX")

            cmd = [
                blender_path, "--background", "--python", str(script_path), "--",
                "auto_low", high, out_low, format_string,
            ]
            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', startupinfo=startupinfo)
            for line in process.stdout:
                self.parse_line(line)
                if "TASK_COMPLETE" in line:
                    self.main_progress.set_direct(100)
                    self.sub_progress.set_direct(100)
            process.wait()
            if process.returncode == 0:
                self.main_progress.set_direct(100)
                self.sub_progress.set_direct(100)
                self.log("✨ 自动低模完成！")
                # 回填低模路径（优先 FBX）
                out_p = Path(out_low)
                candidates = [
                    out_p,
                    out_p.with_suffix(".fbx"),
                    out_p.with_suffix(".glb"),
                    out_p.with_suffix(".obj"),
                ]
                filled = None
                for c in candidates:
                    if c.exists():
                        filled = c
                        break
                if filled:
                    self.low_path.delete(0, tk.END)
                    self.low_path.insert(0, os.path.normpath(str(filled)))
                    self.update_output_path()
                    self.log(f"📥 已填入低模路径: {filled}")
                try:
                    if filled and filled.parent.exists():
                        if os.name == 'nt':
                            os.startfile(filled.parent)
                except Exception:
                    pass
            else:
                self.log("❌ 自动低模进程异常结束。")
        except Exception as e:
            self.log(f"系统错误: {e}")
        finally:
            self.is_baking = False
            self._refresh_action_buttons()
            try:
                self.main_progress.set_direct(100)
                self.sub_progress.set_direct(100)
            except: pass

    def on_tab_changed(self, event):
        """标签切换事件处理函数，在烘焙过程中阻止切换"""
        if self.is_baking and self._current_tab:
            # 如果正在烘焙，恢复到之前的标签页
            self.file_notebook.select(self._current_tab)
            return
        self._refresh_action_buttons()

    def start_auto_low(self):
        self._current_tab = self.file_notebook.select()
        if self.file_notebook.index(self._current_tab) != 0:
            messagebox.showwarning("警告", "自动低模仅支持「单文件」模式。请填写高模文件。")
            return
        h = self.high_path.get().strip()
        if not h or not Path(h).exists():
            messagebox.showwarning("警告", "请先选择有效的高模文件！")
            return
        if not self.blender_exe_path or not Path(self.blender_exe_path).exists():
            messagebox.showerror("错误", "Blender 路径无效！请先通过浏览按钮指定有效的 blender.exe。")
            return

        # 默认输出：高模同目录 name_Low.fbx
        hp = Path(h)
        out_low = str(hp.with_name(f"{hp.stem}_Low.fbx"))
        # 若输出框已有路径，用其目录
        o = self.output_path.get().strip()
        if o:
            try:
                out_low = str(Path(o).with_name(f"{hp.stem}_Low.fbx"))
            except Exception:
                pass

        self.is_baking = True
        self._set_action_buttons_state("disabled")
        self.log_text.delete(1.0, tk.END)
        self.main_progress.set_direct(0)
        self.sub_progress.set_direct(0)
        self.log(f"▶ 自动低模：{h} → {out_low}")
        threading.Thread(target=self.run_auto_low_thread, args=(h, out_low), daemon=True).start()

    def start_bake_low(self):
        self._current_tab = self.file_notebook.select()
        if self.file_notebook.index(self._current_tab) != 0:
            messagebox.showwarning("警告", "烘培低模仅支持「单文件」模式。")
            return
        h = self.high_path.get().strip()
        l = self.low_path.get().strip()
        o = self.output_path.get().strip()
        if not h or not Path(h).exists():
            messagebox.showwarning("警告", "请先选择有效的高模文件！")
            return
        if not o:
            # 空则输出到高模同级目录；有低模时优先用低模名，否则用高模名
            hp = Path(h)
            if l and Path(l).exists():
                lp = Path(l)
                o = str(lp.parent / f"{lp.stem}_baked")
            else:
                o = str(hp.parent / f"{hp.stem}_baked")
            self.output_path.delete(0, tk.END)
            self.output_path.insert(0, os.path.normpath(o))
        if not self.blender_exe_path or not Path(self.blender_exe_path).exists():
            messagebox.showerror("错误", "Blender 路径无效！请先通过浏览按钮指定有效的 blender.exe。")
            return
        if not (self.output_glb_var.get() or self.output_fbx_var.get() or self.output_obj_var.get()):
            messagebox.showwarning("警告", "请至少选择一个输出格式！")
            return

        self.is_baking = True
        self._set_action_buttons_state("disabled")
        self.log_text.delete(1.0, tk.END)
        self.main_progress.set_direct(0)
        self.sub_progress.set_direct(0)
        tip = f"高模={h}" + (f"，低模={l}" if l and Path(l).exists() else "（将从高模复制并 Remesh）")
        self.log(f"▶ 烘培低模：{tip}")
        self.log(f"📤 输出: {os.path.normpath(o)}")
        threading.Thread(target=self.run_bake_thread, args=(h, l, o, "bake_low"), daemon=True).start()

    def start_bake(self):
        # 检查当前是单文件还是批处理模式
        self._current_tab = self.file_notebook.select()
        current_tab = self.file_notebook.index(self._current_tab)
        
        # 设置烘焙状态为True，禁止切换标签页
        self.is_baking = True
        if current_tab == 0:  # 单文件模式
            h, l, o = self.high_path.get(), self.low_path.get(), self.output_path.get()
            if not all([h, l, o]):
                messagebox.showwarning("警告", "请填写所有路径！")
                self.is_baking = False
                return

            if not self.blender_exe_path or not Path(self.blender_exe_path).exists():
                messagebox.showerror("错误", "Blender 路径无效！请先通过浏览按钮指定有效的 blender.exe。")
                self.is_baking = False
                return

            if not (self.output_glb_var.get() or self.output_fbx_var.get() or self.output_obj_var.get()):
                messagebox.showwarning("警告", "请至少选择一个输出格式！")
                self.is_baking = False
                return

            self._set_action_buttons_state("disabled")
            self.log_text.delete(1.0, tk.END)
            self.main_progress.set_direct(0)
            self.sub_progress.set_direct(0)
            threading.Thread(target=self.run_bake_thread, args=(h, l, o, "bake"), daemon=True).start()
        else:  # 批处理模式
            batch_folder = self.batch_folder_var.get()
            if not batch_folder:
                messagebox.showwarning("警告", "请先选择批处理文件夹！")
                self.is_baking = False
                return
            
            # 获取勾选的高低模对
            selected_pairs = [(var, high, low) for var, high, low in self.pair_checkboxes if var.get()]
            if not selected_pairs:
                messagebox.showwarning("警告", "请至少勾选一个高低模对！")
                self.is_baking = False
                return
            
            if not self.blender_exe_path or not Path(self.blender_exe_path).exists():
                messagebox.showerror("错误", "Blender 路径无效！请先通过浏览按钮指定有效的 blender.exe。")
                self.is_baking = False
                return

            if not (self.output_glb_var.get() or self.output_fbx_var.get() or self.output_obj_var.get()):
                messagebox.showwarning("警告", "请至少选择一个输出格式！")
                self.is_baking = False
                return
            
            self._set_action_buttons_state("disabled")
            self.log_text.delete(1.0, tk.END)
            self.main_progress.set_direct(0)
            self.sub_progress.set_direct(0)
            
            # 执行批处理烘焙
            self.log(f"🚀 开始批处理烘焙，共 {len(selected_pairs)} 对文件")
            
            # 创建批处理输出文件夹
            batch_output_dir = os.path.join(batch_folder, "baked_output")
            os.makedirs(batch_output_dir, exist_ok=True)
            
            # 逐个处理勾选的高低模对
            for i, (var, high_file, low_file) in enumerate(selected_pairs, 1):
                high_path = os.path.join(batch_folder, high_file)
                low_path = os.path.join(batch_folder, low_file)
                
                # 生成输出文件名
                base_name = os.path.splitext(low_file)[0]
                # 移除低模后缀
                low_keywords = [k.strip().lower() for k in self.low_keywords_var.get().split(',') if k.strip()]
                if low_keywords:
                    for keyword in low_keywords:
                        if keyword in base_name.lower():
                            base_name = base_name.lower().replace(keyword, '')
                            # 移除可能的连接符
                            base_name = re.sub(r'[_-]+$', '', base_name)
                            break
                
                output_file = os.path.join(batch_output_dir, f"{base_name}_baked")
                
                self.log(f"\n🔄 正在处理第 {i}/{len(selected_pairs)} 对：")
                self.log(f"   高模: {high_file}")
                self.log(f"   低模: {low_file}")
                self.log(f"   输出: {os.path.basename(output_file)}")
                
                # 重置进度条
                self.main_progress.set_direct(0)
                self.sub_progress.set_direct(0)
                
                # 执行烘焙
                self.run_bake_thread(high_path, low_path, output_file)
            
            self.log(f"\n🎉 所有批处理任务已完成！")
            self.log(f"📁 输出文件夹: {batch_output_dir}")
            
            # 尝试打开输出文件夹
            try:
                if os.name == 'nt':
                    os.startfile(batch_output_dir)
                elif os.name == 'posix':
                    subprocess.Popen(['open', batch_output_dir] if sys.platform == 'darwin' else ['xdg-open', batch_output_dir])
                self.log(f"📁 已打开输出文件夹: {batch_output_dir}")
            except Exception as e:
                self.log(f"⚠️ 无法打开输出文件夹: {e}")
            
            # 设置烘焙状态为False，按路径恢复按钮
            self.is_baking = False
            self._refresh_action_buttons()

    def on_closing(self):
        try:
            if hasattr(self, 'main_progress'):
                try:
                    if self.main_progress.smooth_timer:
                        self.root.after_cancel(self.main_progress.smooth_timer)
                except: pass
            if hasattr(self, 'sub_progress'):
                try:
                    if self.sub_progress.smooth_timer:
                        self.root.after_cancel(self.sub_progress.smooth_timer)
                except: pass
        except Exception as e:
            print(f"关闭窗口时清理定时器出错: {e}")
        
        try:
            self.root.destroy()
        except: pass


if __name__ == "__main__":
    try:
        root = tk.Tk()
        root.withdraw()
        app = BakeLauncher(root)
        root.update_idletasks()
        center_window(root, 900, 750)
        root.deiconify()
        root.mainloop()
    except Exception as e:
        error_msg = f"GUI启动失败: {str(e)}\n{traceback.format_exc()}"
        print(error_msg)
        with open("startup_error.log", "w", encoding="utf-8") as f:
            f.write(error_msg)