import os
import sys

os.environ["GDK_DPI_SCALE"] = "1.0"
os.environ["GDK_SCALE"] = "1"

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import customtkinter as ctk
from PIL import Image, ImageTk, ImageOps
import pillow_heif
from send2trash import send2trash

pillow_heif.register_heif_opener()  # type: ignore

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

FONT_FAMILY = "Noto Sans CJK JP" if sys.platform != "win32" else "Yu Gothic UI"

class FontManager:
    """アプリ全体で統一して利用するフォント定義"""
    @classmethod
    def init_fonts(cls):
        cls.TITLE = ctk.CTkFont(family=FONT_FAMILY, size=15, weight="bold")
        cls.SUBTITLE = ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold")
        cls.BODY = ctk.CTkFont(family=FONT_FAMILY, size=12)
        cls.BODY_BOLD = ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold")
        cls.SMALL = ctk.CTkFont(family=FONT_FAMILY, size=11)
        cls.BUTTON = ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold")

class QualityTestDialog(ctk.CTkToplevel):
    def __init__(self, parent, target_file):
        super().__init__(parent)
        self.parent = parent
        self.target_file = target_file
        self.title(f"品質テスト比較 - {target_file}")
        self.geometry("900x650")
        self.minsize(800, 550)
        self.transient(parent)

        self.input_path = os.path.join(parent.target_dir, target_file)
        self.test_qualities = [70, 80, 85, 90]
        self.test_results = {}
        self.selected_q = 85

        self.create_layout()
        threading.Thread(target=self.generate_test_samples, daemon=True).start()

    def create_layout(self):
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=15, pady=10)
        ctk.CTkLabel(top, text="画質レベルを切り替えて容量と劣化度合いを比較できます", font=FontManager.BODY).pack(side="left")

        self.seg_btn = ctk.CTkSegmentedButton(top, values=[f"Q{q}" for q in self.test_qualities], font=FontManager.BODY_BOLD, command=self.on_quality_change)
        self.seg_btn.set("Q85")
        self.seg_btn.pack(side="right")

        self.lbl_info = ctk.CTkLabel(self, text="テスト変換中...", font=FontManager.SUBTITLE, text_color="#29b6f6")
        self.lbl_info.pack(pady=(0, 5))

        view_container = ctk.CTkFrame(self, fg_color="transparent")
        view_container.pack(fill="both", expand=True, padx=10, pady=5)

        v_left = ctk.CTkFrame(view_container)
        v_left.pack(side="left", fill="both", expand=True, padx=(0, 4))
        ctk.CTkLabel(v_left, text="元画像", font=FontManager.BODY_BOLD).pack(pady=4)
        self.canvas_l = tk.Canvas(v_left, bg="#111111", highlightthickness=0)
        self.canvas_l.pack(fill="both", expand=True, padx=5, pady=5)

        v_right = ctk.CTkFrame(view_container)
        v_right.pack(side="right", fill="both", expand=True, padx=(4, 0))
        self.lbl_r_title = ctk.CTkLabel(v_right, text="HEIC (テスト)", font=FontManager.BODY_BOLD)
        self.lbl_r_title.pack(pady=4)
        self.canvas_r = tk.Canvas(v_right, bg="#111111", highlightthickness=0)
        self.canvas_r.pack(fill="both", expand=True, padx=5, pady=5)

        bottom = ctk.CTkFrame(self, height=45, fg_color="transparent")
        bottom.pack(fill="x", padx=15, pady=10)
        ctk.CTkButton(bottom, text="この画質を採用して閉じる", font=FontManager.BUTTON, fg_color="#2e7d32", command=self.apply_and_close).pack(side="right")

    def generate_test_samples(self):
        try:
            with Image.open(self.input_path) as img:
                orig_img = ImageOps.exif_transpose(img).convert("RGB")
                exif = img.info.get("exif")
                icc = img.info.get("icc_profile")

            orig_size = os.path.getsize(self.input_path)
            self.orig_img = orig_img
            self.orig_size = orig_size

            for q in self.test_qualities:
                temp_path = os.path.join(self.parent.target_dir, f".temp_test_q{q}.heic")
                save_args = {"quality": q, "subsampling": "4:2:0"}
                if exif: save_args["exif"] = exif
                if icc: save_args["icc_profile"] = icc
                orig_img.save(temp_path, "HEIF", **save_args)

                heic_size = os.path.getsize(temp_path)
                with Image.open(temp_path) as h_img:
                    self.test_results[q] = {
                        "img": h_img.copy().convert("RGB"),
                        "size": heic_size,
                        "ratio": ((heic_size - orig_size) / orig_size) * 100
                    }
                try: os.remove(temp_path)
                except Exception: pass

            self.after(0, self.update_view)
        except Exception as e:
            self.lbl_info.configure(text=f"エラー: {e}", text_color="#ef5350")

    def on_quality_change(self, val):
        self.selected_q = int(val.replace("Q", ""))
        self.update_view()

    def update_view(self):
        if self.selected_q not in self.test_results:
            return
        data = self.test_results[self.selected_q]
        diff_str = f"{data['ratio']:+.1f}%"
        self.lbl_info.configure(
            text=f"元容量: {self.parent.format_size(self.orig_size)} → Q{self.selected_q} HEIC: {self.parent.format_size(data['size'])} ({diff_str})",
            text_color="#ffffff"
        )
        self.lbl_r_title.configure(text=f"HEIC (Quality: {self.selected_q})")

        cw = self.canvas_l.winfo_width()
        ch = self.canvas_l.winfo_height()
        if cw < 10 or ch < 10:
            self.after(50, self.update_view)
            return

        scale = min(cw / self.orig_img.width, ch / self.orig_img.height)
        dw = int(self.orig_img.width * scale)
        dh = int(self.orig_img.height * scale)

        img_l = self.orig_img.resize((dw, dh), Image.Resampling.BILINEAR)
        img_r = data["img"].resize((dw, dh), Image.Resampling.BILINEAR)

        self.tk_l = ImageTk.PhotoImage(img_l)
        self.tk_r = ImageTk.PhotoImage(img_r)

        self.canvas_l.delete("all")
        self.canvas_l.create_image(cw // 2, ch // 2, image=self.tk_l, anchor="center")
        self.canvas_r.delete("all")
        self.canvas_r.create_image(cw // 2, ch // 2, image=self.tk_r, anchor="center")

    def apply_and_close(self):
        self.parent.slider_quality.set(self.selected_q)
        self.parent.update_quality_label(self.selected_q)
        self.destroy()

class SettingsDialog(ctk.CTkToplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("設定")
        self.geometry("400x300")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        ctk.CTkLabel(self, text="変換設定", font=FontManager.TITLE).pack(anchor="w", padx=20, pady=(15, 10))

        self.chk_exif = ctk.CTkCheckBox(self, text="Exifメタデータを保持する (日時/位置/端末等)", font=FontManager.BODY, variable=parent.cfg_keep_exif)
        self.chk_exif.pack(anchor="w", padx=25, pady=8)

        self.chk_icc = ctk.CTkCheckBox(self, text="カラープロファイル (ICC) を保持する", font=FontManager.BODY, variable=parent.cfg_keep_icc)
        self.chk_icc.pack(anchor="w", padx=25, pady=8)

        self.chk_overwrite = ctk.CTkCheckBox(self, text="既存の同名HEICファイルを上書きする", font=FontManager.BODY, variable=parent.cfg_overwrite)
        self.chk_overwrite.pack(anchor="w", padx=25, pady=8)

        btn_close = ctk.CTkButton(self, text="閉じる", width=100, font=FontManager.BUTTON, command=self.destroy)
        btn_close.pack(pady=20)

class ModernHeicApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("HEIC Studio - Convert & Compare")
        self.geometry("1280x860")
        self.minsize(1020, 720)

        try:
            self.tk.call('tk', 'scaling', 1.25)
        except Exception:
            pass

        self.init_system_fonts()
        FontManager.init_fonts()

        self.cfg_keep_exif = tk.BooleanVar(value=True)
        self.cfg_keep_icc = tk.BooleanVar(value=True)
        self.cfg_overwrite = tk.BooleanVar(value=False)

        self.target_dir = ""
        self.convert_file_list = []
        self.compare_pairs = []

        self.preview_convert_raw = None
        self.preview_convert_zoomed = False
        self.prev_pan_x = 0
        self.prev_pan_y = 0
        self.prev_drag_x = 0
        self.prev_drag_y = 0

        self.zoom_scale = 1.0
        self.pan_x = 0
        self.pan_y = 0
        self.drag_start_x = 0
        self.drag_start_y = 0
        self.img_orig_raw = None
        self.img_heic_raw = None
        self._render_job = None
        self.is_converting = False
        self.cancel_requested = False

        self.create_layout()
        self.bind_shortcuts()

    def init_system_fonts(self):
        """Tkinter内部の共通フォントも同一フォントファミリに強制統一"""
        for font_name in ("TkDefaultFont", "TkTextFont", "TkHeadingFont", "TkMenuFont"):
            try:
                self.option_add(f"*Font", FONT_FAMILY)
            except Exception:
                pass

    def create_layout(self):
        top_frame = ctk.CTkFrame(self, height=54, corner_radius=8)
        top_frame.pack(fill="x", padx=15, pady=(15, 10))

        btn_dir = ctk.CTkButton(top_frame, text="フォルダ選択", font=FontManager.BUTTON, width=120, height=34, command=self.select_directory)
        btn_dir.pack(side="left", padx=12, pady=10)

        self.lbl_dir = ctk.CTkLabel(top_frame, text="フォルダが選択されていません", font=FontManager.BODY, anchor="w", text_color="#d0d0d0")
        self.lbl_dir.pack(side="left", fill="x", expand=True, padx=10)

        btn_settings = ctk.CTkButton(top_frame, text="⚙ 設定", font=FontManager.BUTTON, width=75, height=34, fg_color="#455a64", hover_color="#37474f", command=self.open_settings)
        btn_settings.pack(side="right", padx=(5, 12), pady=10)

        btn_reload = ctk.CTkButton(top_frame, text="更新", font=FontManager.BUTTON, width=75, height=34, command=self.reload_data)
        btn_reload.pack(side="right", padx=5, pady=10)

        self.tabview = ctk.CTkTabview(self, corner_radius=8)
        self.tabview._segmented_button.configure(font=FontManager.BODY_BOLD)
        self.tabview.pack(fill="both", expand=True, padx=15, pady=(0, 15))
        self.tab_convert = self.tabview.add("変換モード")
        self.tab_compare = self.tabview.add("比較・整理モード")

        self.setup_convert_tab()
        self.setup_compare_tab()

    def open_settings(self):
        SettingsDialog(self)

    def setup_convert_tab(self):
        pane = ctk.CTkFrame(self.tab_convert, fg_color="transparent")
        pane.pack(fill="both", expand=True, padx=5, pady=5)

        left_frame = ctk.CTkFrame(pane, width=540)
        left_frame.pack(side="left", fill="both", padx=(0, 10), pady=0)
        left_frame.pack_propagate(False)

        tool_bar = ctk.CTkFrame(left_frame, fg_color="transparent")
        tool_bar.pack(fill="x", padx=5, pady=6)

        ctk.CTkButton(tool_bar, text="全選択", font=FontManager.SMALL, width=75, height=28, command=self.select_all_convert).pack(side="left", padx=3)
        ctk.CTkButton(tool_bar, text="解除", font=FontManager.SMALL, width=75, height=28, command=self.deselect_all_convert).pack(side="left", padx=3)

        btn_test_q = ctk.CTkButton(tool_bar, text="選択画像の品質テスト比較", font=FontManager.SMALL, fg_color="#6a1b9a", hover_color="#4a148c", height=28, command=self.open_quality_tester)
        btn_test_q.pack(side="right", padx=3)

        tree_frame = ctk.CTkFrame(left_frame)
        tree_frame.pack(fill="both", expand=True, padx=5, pady=5)

        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Treeview",
            background="#252526",
            foreground="#f0f0f0",
            fieldbackground="#252526",
            rowheight=30,
            borderwidth=0,
            font=(FONT_FAMILY, 11)
        )
        style.map("Treeview", background=[("selected", "#0e639c")], foreground=[("selected", "#ffffff")])
        style.configure(
            "Treeview.Heading",
            background="#333333",
            foreground="#ffffff",
            relief="flat",
            font=(FONT_FAMILY, 11, "bold"),
            padding=(5, 5)
        )

        self.tree_convert = ttk.Treeview(tree_frame, columns=("name", "orig_size", "heic_size", "ratio"), show="headings", selectmode="extended")
        self.tree_convert.heading("name", text="ファイル名")
        self.tree_convert.heading("orig_size", text="元サイズ")
        self.tree_convert.heading("heic_size", text="HEIC")
        self.tree_convert.heading("ratio", text="削減率")
        self.tree_convert.column("name", width=220)
        self.tree_convert.column("orig_size", width=85)
        self.tree_convert.column("heic_size", width=85)
        self.tree_convert.column("ratio", width=80)

        sb_convert = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree_convert.yview)
        self.tree_convert.configure(yscrollcommand=sb_convert.set)
        self.tree_convert.pack(side="left", fill="both", expand=True)
        sb_convert.pack(side="right", fill="y")
        self.tree_convert.bind("<<TreeviewSelect>>", self.on_convert_list_select)

        right_frame = ctk.CTkFrame(pane)
        right_frame.pack(side="right", fill="both", expand=True, pady=0)

        preview_header = ctk.CTkFrame(right_frame, fg_color="transparent")
        preview_header.pack(fill="x", padx=15, pady=(10, 4))

        ctk.CTkLabel(preview_header, text="プレビュー (クリックで等倍/全体切替)", font=FontManager.SUBTITLE).pack(side="left")
        self.lbl_prev_mode = ctk.CTkLabel(preview_header, text="[ 全体表示 ]", font=FontManager.BODY, text_color="#29b6f6")
        self.lbl_prev_mode.pack(side="right")

        self.preview_convert_canvas = tk.Canvas(right_frame, bg="#141414", highlightthickness=0)
        self.preview_convert_canvas.pack(fill="both", expand=True, padx=15, pady=5)
        self.preview_convert_canvas.bind("<Button-1>", self.on_preview_convert_click)
        self.preview_convert_canvas.bind("<B1-Motion>", self.on_preview_convert_drag)

        ctrl_frame = ctk.CTkFrame(right_frame, height=140)
        ctrl_frame.pack(fill="x", padx=15, pady=(8, 15))

        q_frame = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        q_frame.pack(fill="x", padx=15, pady=(10, 4))
        self.lbl_quality = ctk.CTkLabel(q_frame, text="画質: 85 【 おすすめ (推奨) 】", font=FontManager.SUBTITLE)
        self.lbl_quality.pack(side="left")

        ctk.CTkButton(q_frame, text="おすすめ (85)", font=FontManager.SMALL, width=90, height=26, fg_color="#2e7d32", hover_color="#1b5e20", command=self.set_recommended_quality).pack(side="right", padx=(10, 0))

        self.slider_quality = ctk.CTkSlider(q_frame, from_=1, to=100, number_of_steps=99, command=self.update_quality_label)
        self.slider_quality.set(85)
        self.slider_quality.pack(side="right", fill="x", expand=True, padx=(15, 0))

        btn_row = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        btn_row.pack(fill="x", padx=15, pady=(6, 4))

        self.btn_convert_run = ctk.CTkButton(btn_row, text="選択したファイルをHEICに変換 (並列高速化)", height=38, font=FontManager.BUTTON, command=self.start_conversion)
        self.btn_convert_run.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self.btn_convert_cancel = ctk.CTkButton(btn_row, text="中止", width=80, height=38, font=FontManager.BUTTON, fg_color="#555555", hover_color="#333333", state="disabled", command=self.cancel_conversion)
        self.btn_convert_cancel.pack(side="right")

        self.progress_bar = ctk.CTkProgressBar(ctrl_frame)
        self.progress_bar.set(0)
        self.progress_bar.pack(fill="x", padx=15, pady=(3, 3))

        self.lbl_convert_status = ctk.CTkLabel(ctrl_frame, text="待機中", font=FontManager.SMALL, text_color="#a0a0a0")
        self.lbl_convert_status.pack(padx=15, pady=(0, 6))

    def setup_compare_tab(self):
        pane = ctk.CTkFrame(self.tab_compare, fg_color="transparent")
        pane.pack(fill="both", expand=True, padx=5, pady=5)

        summary_card = ctk.CTkFrame(pane, height=48, fg_color="#202020", corner_radius=6)
        summary_card.pack(fill="x", padx=0, pady=(0, 8))
        self.lbl_summary = ctk.CTkLabel(summary_card, text="ペア: 0件 | 元合計: 0 MB → HEIC合計: 0 MB (削減率: 0.0%)", font=FontManager.SUBTITLE, text_color="#ffffff")
        self.lbl_summary.pack(side="left", padx=15, pady=10)

        body_frame = ctk.CTkFrame(pane, fg_color="transparent")
        body_frame.pack(fill="both", expand=True)

        left_frame = ctk.CTkFrame(body_frame, width=470)
        left_frame.pack(side="left", fill="both", padx=(0, 10))
        left_frame.pack_propagate(False)

        tree_frame2 = ctk.CTkFrame(left_frame)
        tree_frame2.pack(fill="both", expand=True, padx=5, pady=5)

        self.tree_compare = ttk.Treeview(tree_frame2, columns=("name", "orig_size", "heic_size", "ratio"), show="headings", selectmode="browse")
        self.tree_compare.heading("name", text="ファイル名")
        self.tree_compare.heading("orig_size", text="元容量")
        self.tree_compare.heading("heic_size", text="HEIC")
        self.tree_compare.heading("ratio", text="削減率")
        self.tree_compare.column("name", width=170)
        self.tree_compare.column("orig_size", width=85)
        self.tree_compare.column("heic_size", width=85)
        self.tree_compare.column("ratio", width=75)

        sb_compare = ttk.Scrollbar(tree_frame2, orient="vertical", command=self.tree_compare.yview)
        self.tree_compare.configure(yscrollcommand=sb_compare.set)
        self.tree_compare.pack(side="left", fill="both", expand=True)
        sb_compare.pack(side="right", fill="y")
        self.tree_compare.bind("<<TreeviewSelect>>", self.on_compare_select)

        right_frame = ctk.CTkFrame(body_frame)
        right_frame.pack(side="right", fill="both", expand=True)

        tool_nav = ctk.CTkFrame(right_frame, height=44, fg_color="transparent")
        tool_nav.pack(fill="x", padx=10, pady=5)

        ctk.CTkButton(tool_nav, text="全体表示 (リセット)", font=FontManager.BUTTON, width=130, height=32, command=self.reset_zoom).pack(side="left", padx=5)
        self.lbl_zoom = ctk.CTkLabel(tool_nav, text="拡大率: 100%", font=FontManager.BODY, text_color="#c0c0c0")
        self.lbl_zoom.pack(side="left", padx=12)

        self.btn_del_orig = ctk.CTkButton(tool_nav, text="元画像をゴミ箱へ (Del)", font=FontManager.BUTTON, fg_color="#c62828", hover_color="#8e0000", height=32, command=self.delete_original)
        self.btn_del_orig.pack(side="right", padx=5)

        self.btn_del_heic = ctk.CTkButton(tool_nav, text="HEICをゴミ箱へ (H)", font=FontManager.BUTTON, fg_color="#37474f", hover_color="#212121", height=32, command=self.delete_heic)
        self.btn_del_heic.pack(side="right", padx=5)

        viewers_container = ctk.CTkFrame(right_frame, fg_color="transparent")
        viewers_container.pack(fill="both", expand=True, padx=5, pady=5)

        view_l = ctk.CTkFrame(viewers_container)
        view_l.pack(side="left", fill="both", expand=True, padx=(0, 4))
        self.lbl_view_orig_title = ctk.CTkLabel(view_l, text="元画像 (JPG/PNG)", font=FontManager.SUBTITLE)
        self.lbl_view_orig_title.pack(anchor="w", padx=12, pady=(6, 0))
        self.canvas_orig = tk.Canvas(view_l, bg="#0d0d0d", highlightthickness=0)
        self.canvas_orig.pack(fill="both", expand=True, padx=6, pady=6)

        view_r = ctk.CTkFrame(viewers_container)
        view_r.pack(side="right", fill="both", expand=True, padx=(4, 0))
        self.lbl_view_heic_title = ctk.CTkLabel(view_r, text="HEIC", font=FontManager.SUBTITLE)
        self.lbl_view_heic_title.pack(anchor="w", padx=12, pady=(6, 0))
        self.canvas_heic = tk.Canvas(view_r, bg="#0d0d0d", highlightthickness=0)
        self.canvas_heic.pack(fill="both", expand=True, padx=6, pady=6)

        for cv in (self.canvas_orig, self.canvas_heic):
            cv.bind("<ButtonPress-1>", self.start_pan)
            cv.bind("<B1-Motion>", self.do_pan)
            cv.bind("<MouseWheel>", self.do_zoom)
            cv.bind("<Button-4>", lambda e: self.do_zoom_linux(1))
            cv.bind("<Button-5>", lambda e: self.do_zoom_linux(-1))

    def bind_shortcuts(self):
        self.bind("<Delete>", lambda e: self.delete_original())
        self.bind("<d>", lambda e: self.delete_original())
        self.bind("<D>", lambda e: self.delete_original())
        self.bind("<h>", lambda e: self.delete_heic())
        self.bind("<H>", lambda e: self.delete_heic())

    def set_recommended_quality(self):
        self.slider_quality.set(85)
        self.update_quality_label(85)

    def update_quality_label(self, val):
        q = int(val)
        if q < 60:
            status = "低画質 (容量極小)"
        elif q < 80:
            status = "標準 (バランス)"
        elif 80 <= q <= 88:
            status = "おすすめ (推奨)"
        elif 89 <= q <= 94:
            status = "高画質"
        else:
            status = "過剰 (容量増加の恐れ)"
        self.lbl_quality.configure(text=f"画質: {q} 【 {status} 】")

    def select_directory(self):
        d = filedialog.askdirectory()
        if d:
            self.target_dir = os.path.abspath(d)
            self.lbl_dir.configure(text=self.target_dir, text_color="#ffffff")
            self.reload_data()

    def reload_data(self):
        if not self.target_dir or not os.path.exists(self.target_dir):
            return
        self.scan_convert_files()
        self.scan_compare_pairs()

    def scan_convert_files(self):
        for item in self.tree_convert.get_children():
            self.tree_convert.delete(item)
        self.convert_file_list = []

        valid_exts = (".jpg", ".jpeg")
        try:
            files = sorted(os.listdir(self.target_dir))
        except Exception:
            return

        for f in files:
            name, ext = os.path.splitext(f)
            if ext.lower() in valid_exts:
                p_orig = os.path.join(self.target_dir, f)
                s_orig = os.path.getsize(p_orig)

                heic_candidates = [f"{name}.heic", f"{name}.HEIC"]
                p_heic = None
                for c in heic_candidates:
                    cand_path = os.path.join(self.target_dir, c)
                    if os.path.exists(cand_path):
                        p_heic = cand_path
                        break

                if p_heic:
                    s_heic = os.path.getsize(p_heic)
                    heic_str = self.format_size(s_heic)
                    ratio = ((s_heic - s_orig) / s_orig) * 100 if s_orig > 0 else 0
                    ratio_str = f"{ratio:+.1f}%"
                else:
                    heic_str = "-"
                    ratio_str = "-"

                self.convert_file_list.append(f)
                self.tree_convert.insert("", "end", iid=f, values=(
                    f,
                    self.format_size(s_orig),
                    heic_str,
                    ratio_str
                ))

    def scan_compare_pairs(self):
        for item in self.tree_compare.get_children():
            self.tree_compare.delete(item)
        self.compare_pairs = []

        try:
            files = os.listdir(self.target_dir)
        except Exception:
            return

        orig_exts = {".jpg", ".jpeg", ".png"}
        heic_map = {}
        orig_map = {}

        for f in files:
            base, ext = os.path.splitext(f)
            ext_l = ext.lower()
            if ext_l == ".heic":
                heic_map[base.lower()] = f
            elif ext_l in orig_exts:
                orig_map[base.lower()] = f

        total_orig_bytes = 0
        total_heic_bytes = 0
        pair_count = 0

        for base_key in sorted(orig_map.keys()):
            if base_key in heic_map:
                orig_file = orig_map[base_key]
                heic_file = heic_map[base_key]
                pair_count += 1

                p_orig = os.path.join(self.target_dir, orig_file)
                p_heic = os.path.join(self.target_dir, heic_file)

                s_orig = os.path.getsize(p_orig)
                s_heic = os.path.getsize(p_heic)
                total_orig_bytes += s_orig
                total_heic_bytes += s_heic

                ratio = ((s_heic - s_orig) / s_orig) * 100 if s_orig > 0 else 0
                ratio_str = f"{ratio:+.1f}%"

                self.compare_pairs.append({
                    "base": base_key,
                    "orig_file": orig_file,
                    "heic_file": heic_file,
                    "orig_size": s_orig,
                    "heic_size": s_heic,
                    "ratio_str": ratio_str
                })

                self.tree_compare.insert("", "end", iid=base_key, values=(
                    orig_file,
                    self.format_size(s_orig),
                    self.format_size(s_heic),
                    ratio_str
                ))

        if total_orig_bytes > 0:
            diff_ratio = ((total_heic_bytes - total_orig_bytes) / total_orig_bytes) * 100
            diff_mb = (total_orig_bytes - total_heic_bytes) / (1024 * 1024)
            self.lbl_summary.configure(
                text=f"ペア: {pair_count}件 | 元合計: {self.format_size(total_orig_bytes)} → HEIC合計: {self.format_size(total_heic_bytes)} | 削減量: {diff_mb:.1f}MB ({diff_ratio:+.1f}%)"
            )
        else:
            self.lbl_summary.configure(text="ペア: 0件 | 元合計: 0 MB → HEIC合計: 0 MB (削減率: 0.0%)")

    def format_size(self, b):
        if b < 1024 * 1024:
            return f"{b / 1024:.1f} KB"
        return f"{b / (1024 * 1024):.2f} MB"

    def select_all_convert(self):
        items = self.tree_convert.get_children()
        self.tree_convert.selection_set(items)

    def deselect_all_convert(self):
        self.tree_convert.selection_set()

    def open_quality_tester(self):
        sel = self.tree_convert.selection()
        if not sel:
            messagebox.showwarning("案内", "テスト比較したい画像をリストから1件選択してください。")
            return
        target = sel[0]
        QualityTestDialog(self, target)

    def on_convert_list_select(self, event):
        sel = self.tree_convert.selection()
        if not sel:
            return
        f = sel[0]
        path = os.path.join(self.target_dir, f)
        self.load_convert_preview(path)

    def load_convert_preview(self, path):
        try:
            with Image.open(path) as img:
                self.preview_convert_raw = ImageOps.exif_transpose(img).convert("RGB")
            self.preview_convert_zoomed = False
            self.prev_pan_x = 0
            self.prev_pan_y = 0
            self.lbl_prev_mode.configure(text="[ 全体表示 ]")
            self.render_convert_preview()
        except Exception:
            self.preview_convert_raw = None
            self.preview_convert_canvas.delete("all")

    def on_preview_convert_click(self, event):
        if self.preview_convert_raw is None:
            return
        self.preview_convert_zoomed = not self.preview_convert_zoomed
        self.prev_pan_x = 0
        self.prev_pan_y = 0
        self.prev_drag_x = event.x
        self.prev_drag_y = event.y
        self.lbl_prev_mode.configure(text="[ 等倍表示 (ドラッグ移動可) ]" if self.preview_convert_zoomed else "[ 全体表示 ]")
        self.render_convert_preview()

    def on_preview_convert_drag(self, event):
        if not self.preview_convert_zoomed or self.preview_convert_raw is None:
            return
        dx = event.x - self.prev_drag_x
        dy = event.y - self.prev_drag_y
        self.prev_drag_x = event.x
        self.prev_drag_y = event.y
        self.prev_pan_x += dx
        self.prev_pan_y += dy
        self.render_convert_preview()

    def render_convert_preview(self):
        if self.preview_convert_raw is None:
            return

        cw = self.preview_convert_canvas.winfo_width()
        ch = self.preview_convert_canvas.winfo_height()
        if cw < 10 or ch < 10:
            return

        img_w, img_h = self.preview_convert_raw.size

        if not self.preview_convert_zoomed:
            scale = min(cw / img_w, ch / img_h)
            disp_w = max(1, int(img_w * scale))
            disp_h = max(1, int(img_h * scale))

            disp_img = self.preview_convert_raw.resize((disp_w, disp_h), Image.Resampling.BILINEAR)
            self.tk_convert_preview = ImageTk.PhotoImage(disp_img)
            self.preview_convert_canvas.delete("all")
            self.preview_convert_canvas.create_image(cw // 2, ch // 2, image=self.tk_convert_preview, anchor="center")
        else:
            center_x = cw // 2 + self.prev_pan_x
            center_y = ch // 2 + self.prev_pan_y

            crop_l = int((cw // 2 - center_x))
            crop_t = int((ch // 2 - center_y))
            crop_r = crop_l + cw
            crop_b = crop_t + ch

            crop_l_clamped = max(0, min(img_w, crop_l))
            crop_t_clamped = max(0, min(img_h, crop_t))
            crop_r_clamped = max(0, min(img_w, crop_r))
            crop_b_clamped = max(0, min(img_h, crop_b))

            if crop_r_clamped > crop_l_clamped and crop_b_clamped > crop_t_clamped:
                cropped = self.preview_convert_raw.crop((crop_l_clamped, crop_t_clamped, crop_r_clamped, crop_b_clamped))
                self.tk_convert_preview = ImageTk.PhotoImage(cropped)
                self.preview_convert_canvas.delete("all")
                self.preview_convert_canvas.create_image(crop_l_clamped + center_x, crop_t_clamped + center_y, image=self.tk_convert_preview, anchor="center")

    def start_conversion(self):
        sel = self.tree_convert.selection()
        if not sel:
            messagebox.showwarning("警告", "変換するファイルをリストから選択してください。")
            return

        self.btn_convert_run.configure(state="disabled")
        self.btn_convert_cancel.configure(state="normal")
        self.is_converting = True
        self.cancel_requested = False
        q = int(self.slider_quality.get())

        threading.Thread(target=self.run_parallel_conversion, args=(list(sel), q), daemon=True).start()

    def cancel_conversion(self):
        if self.is_converting:
            self.cancel_requested = True
            self.lbl_convert_status.configure(text="中断しています...")

    def _convert_single_image(self, filename, quality, keep_exif, keep_icc, overwrite):
        """1枚の画像をHEIC形式に変換するワーカー関数（マルチスレッドから呼び出される）"""
        if self.cancel_requested:
            return False, filename

        in_path = os.path.join(self.target_dir, filename)
        base = os.path.splitext(filename)[0]
        out_path = os.path.join(self.target_dir, base + ".heic")

        if os.path.exists(out_path) and not overwrite:
            return True, filename

        try:
            with Image.open(in_path) as img:
                if img.mode != "RGB":
                    img = img.convert("RGB")

                save_kwargs = {
                    "quality": quality,
                    "subsampling": "4:2:0"
                }

                if keep_exif:
                    exif = img.info.get("exif")
                    if exif:
                        save_kwargs["exif"] = exif

                if keep_icc:
                    icc = img.info.get("icc_profile")
                    if icc:
                        save_kwargs["icc_profile"] = icc

                img.save(out_path, "HEIF", **save_kwargs)
            return True, filename
        except Exception as e:
            print(f"Error converting {filename}: {e}", file=sys.stderr)
            return False, filename

    def run_parallel_conversion(self, targets, quality):
        """CPUコア数を活かした完全並列HEICエンコード処理"""
        total = len(targets)
        success = 0
        completed = 0

        keep_exif = self.cfg_keep_exif.get()
        keep_icc = self.cfg_keep_icc.get()
        overwrite = self.cfg_overwrite.get()

        # 論理CPUコア数に応じた並列ワーカー数（最大8）
        max_workers = min(os.cpu_count() or 4, 8)

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_file = {
                executor.submit(
                    self._convert_single_image,
                    fn, quality, keep_exif, keep_icc, overwrite
                ): fn for fn in targets
            }

            for future in as_completed(future_to_file):
                if self.cancel_requested:
                    executor.shutdown(wait=False, cancel_futures=True)
                    break

                ok, fn = future.result()
                completed += 1
                if ok:
                    success += 1

                prog = completed / total
                self.progress_bar.set(prog)
                self.lbl_convert_status.configure(text=f"並列変換中 ({completed}/{total}): {fn}")

        self.is_converting = False
        self.btn_convert_run.configure(state="normal")
        self.btn_convert_cancel.configure(state="disabled")

        if self.cancel_requested:
            self.lbl_convert_status.configure(text=f"中断完了: {success}/{total} 件を変換しました")
        else:
            self.progress_bar.set(1.0)
            self.lbl_convert_status.configure(text=f"完了: {success}/{total} 件を変換しました (並列スレッド数: {max_workers})")

        self.after(0, self.reload_data)

    def on_compare_select(self, event):
        sel = self.tree_compare.selection()
        if not sel:
            return
        base = sel[0]
        match = next((item for item in self.compare_pairs if item["base"] == base), None)
        if not match:
            return

        p_orig = os.path.join(self.target_dir, match["orig_file"])
        p_heic = os.path.join(self.target_dir, match["heic_file"])

        try:
            with Image.open(p_orig) as io:
                self.img_orig_raw = ImageOps.exif_transpose(io).convert("RGB")
            with Image.open(p_heic) as ih:
                self.img_heic_raw = ImageOps.exif_transpose(ih).convert("RGB")
        except Exception as e:
            print(f"Load error: {e}", file=sys.stderr)
            return

        self.lbl_view_orig_title.configure(text=f"元画像: {match['orig_file']} ({self.format_size(match['orig_size'])})")
        self.lbl_view_heic_title.configure(text=f"HEIC: {match['heic_file']} ({self.format_size(match['heic_size'])}) [{match['ratio_str']}]")
        self.reset_zoom()

    def reset_zoom(self):
        if self.img_orig_raw is None:
            return
        self.zoom_scale = 1.0
        self.pan_x = 0
        self.pan_y = 0
        self.lbl_zoom.configure(text="拡大率: 100%")
        self.schedule_render()

    def start_pan(self, event):
        self.drag_start_x = event.x
        self.drag_start_y = event.y

    def do_pan(self, event):
        if self.img_orig_raw is None:
            return
        dx = event.x - self.drag_start_x
        dy = event.y - self.drag_start_y
        self.drag_start_x = event.x
        self.drag_start_y = event.y

        self.pan_x += dx
        self.pan_y += dy
        self.schedule_render()

    def do_zoom(self, event):
        factor = 1.15 if event.delta > 0 else 0.85
        self.apply_zoom(factor)

    def do_zoom_linux(self, direction):
        factor = 1.15 if direction > 0 else 0.85
        self.apply_zoom(factor)

    def apply_zoom(self, factor):
        if self.img_orig_raw is None:
            return
        new_scale = self.zoom_scale * factor
        if 0.1 <= new_scale <= 20.0:
            self.zoom_scale = new_scale
            self.lbl_zoom.configure(text=f"拡大率: {int(self.zoom_scale * 100)}%")
            self.schedule_render()

    def schedule_render(self):
        if self._render_job is not None:
            self.after_cancel(self._render_job)
        self._render_job = self.after_idle(self.render_compare_views)

    def render_compare_views(self):
        self._render_job = None
        if self.img_orig_raw is None or self.img_heic_raw is None:
            return

        cw = self.canvas_orig.winfo_width()
        ch = self.canvas_orig.winfo_height()
        if cw < 10 or ch < 10:
            return

        img_w, img_h = self.img_orig_raw.size

        base_scale = min(cw / img_w, ch / img_h)
        cur_scale = base_scale * self.zoom_scale

        disp_w = int(img_w * cur_scale)
        disp_h = int(img_h * cur_scale)

        center_x = cw // 2 + self.pan_x
        center_y = ch // 2 + self.pan_y

        box_l = center_x - disp_w // 2
        box_t = center_y - disp_h // 2
        box_r = box_l + disp_w
        box_b = box_t + disp_h

        inter_l = max(0, box_l)
        inter_t = max(0, box_t)
        inter_r = min(cw, box_r)
        inter_b = min(ch, box_b)

        if inter_r <= inter_l or inter_b <= inter_t:
            self.canvas_orig.delete("all")
            self.canvas_heic.delete("all")
            return

        crop_x0 = int((inter_l - box_l) / cur_scale)
        crop_y0 = int((inter_t - box_t) / cur_scale)
        crop_x1 = int((inter_r - box_l) / cur_scale)
        crop_y1 = int((inter_b - box_t) / cur_scale)

        crop_x0 = max(0, min(img_w, crop_x0))
        crop_y0 = max(0, min(img_h, crop_y0))
        crop_x1 = max(0, min(img_w, crop_x1))
        crop_y1 = max(0, min(img_h, crop_y1))

        draw_w = inter_r - inter_l
        draw_h = inter_b - inter_t

        if crop_x1 > crop_x0 and crop_y1 > crop_y0 and draw_w > 0 and draw_h > 0:
            resample_mode = Image.Resampling.NEAREST if self.zoom_scale >= 1.5 else Image.Resampling.BILINEAR
            crop_o = self.img_orig_raw.crop((crop_x0, crop_y0, crop_x1, crop_y1)).resize((draw_w, draw_h), resample_mode)
            crop_h = self.img_heic_raw.crop((crop_x0, crop_y0, crop_x1, crop_y1)).resize((draw_w, draw_h), resample_mode)

            self.tk_view_orig = ImageTk.PhotoImage(crop_o)
            self.tk_view_heic = ImageTk.PhotoImage(crop_h)

            self.canvas_orig.delete("all")
            self.canvas_orig.create_image(inter_l, inter_t, image=self.tk_view_orig, anchor="nw")

            self.canvas_heic.delete("all")
            self.canvas_heic.create_image(inter_l, inter_t, image=self.tk_view_heic, anchor="nw")

    def delete_original(self):
        sel = self.tree_compare.selection()
        if not sel:
            return
        base = sel[0]
        match = next((item for item in self.compare_pairs if item["base"] == base), None)
        if not match:
            return

        p = os.path.join(self.target_dir, match["orig_file"])
        try:
            send2trash(p)
            self.step_next_compare_item()
        except Exception as e:
            messagebox.showerror("エラー", f"ゴミ箱への移動に失敗しました: {e}")

    def delete_heic(self):
        sel = self.tree_compare.selection()
        if not sel:
            return
        base = sel[0]
        match = next((item for item in self.compare_pairs if item["base"] == base), None)
        if not match:
            return

        p = os.path.join(self.target_dir, match["heic_file"])
        try:
            send2trash(p)
            self.step_next_compare_item()
        except Exception as e:
            messagebox.showerror("エラー", f"ゴミ箱への移動に失敗しました: {e}")

    def step_next_compare_item(self):
        sel = self.tree_compare.selection()
        if not sel:
            self.reload_data()
            return
        curr_id = sel[0]
        children = self.tree_compare.get_children()
        next_id = None
        for i, c in enumerate(children):
            if c == curr_id:
                if i + 1 < len(children):
                    next_id = children[i + 1]
                elif i - 1 >= 0:
                    next_id = children[i - 1]
                break

        self.reload_data()

        if next_id and self.tree_compare.exists(next_id):
            self.tree_compare.selection_set(next_id)
            self.tree_compare.see(next_id)
            self.on_compare_select(None)
        else:
            self.img_orig_raw = None
            self.img_heic_raw = None
            self.canvas_orig.delete("all")
            self.canvas_heic.delete("all")
            self.lbl_view_orig_title.configure(text="元画像")
            self.lbl_view_heic_title.configure(text="HEIC")

if __name__ == "__main__":
    app = ModernHeicApp()
    app.mainloop()