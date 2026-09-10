import os
import sys

os.environ["GDK_DPI_SCALE"] = "1.0"
os.environ["GDK_SCALE"] = "1"

import threading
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

FONT_FAMILY = "Noto Sans CJK JP"

class ModernHeicApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("HEIC Studio - Convert & Compare")
        self.geometry("1240x840")
        self.minsize(1000, 700)

        try:
            self.tk.call('tk', 'scaling', 1.25)
        except Exception:
            pass

        self.target_dir = ""
        self.convert_file_list = []
        self.compare_pairs = []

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

    def create_layout(self):
        top_frame = ctk.CTkFrame(self, height=54, corner_radius=8)
        top_frame.pack(fill="x", padx=15, pady=(15, 10))

        btn_dir = ctk.CTkButton(top_frame, text="フォルダ選択", font=(FONT_FAMILY, 13, "bold"), width=120, height=34, command=self.select_directory)
        btn_dir.pack(side="left", padx=12, pady=10)

        self.lbl_dir = ctk.CTkLabel(top_frame, text="フォルダが選択されていません", font=(FONT_FAMILY, 13), anchor="w", text_color="#d0d0d0")
        self.lbl_dir.pack(side="left", fill="x", expand=True, padx=10)

        btn_reload = ctk.CTkButton(top_frame, text="更新", font=(FONT_FAMILY, 13), width=80, height=34, command=self.reload_data)
        btn_reload.pack(side="right", padx=12, pady=10)

        self.tabview = ctk.CTkTabview(self, corner_radius=8)
        self.tabview.pack(fill="both", expand=True, padx=15, pady=(0, 15))
        self.tab_convert = self.tabview.add("変換モード")
        self.tab_compare = self.tabview.add("比較・整理モード")

        self.setup_convert_tab()
        self.setup_compare_tab()

    def setup_convert_tab(self):
        pane = ctk.CTkFrame(self.tab_convert, fg_color="transparent")
        pane.pack(fill="both", expand=True, padx=5, pady=5)

        left_frame = ctk.CTkFrame(pane, width=480)
        left_frame.pack(side="left", fill="both", padx=(0, 10), pady=0)
        left_frame.pack_propagate(False)

        tool_bar = ctk.CTkFrame(left_frame, fg_color="transparent")
        tool_bar.pack(fill="x", padx=5, pady=6)

        ctk.CTkButton(tool_bar, text="全選択", font=(FONT_FAMILY, 12), width=75, height=28, command=self.select_all_convert).pack(side="left", padx=3)
        ctk.CTkButton(tool_bar, text="解除", font=(FONT_FAMILY, 12), width=75, height=28, command=self.deselect_all_convert).pack(side="left", padx=3)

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

        self.tree_convert = ttk.Treeview(tree_frame, columns=("name", "date"), show="headings", selectmode="extended")
        self.tree_convert.heading("name", text="ファイル名")
        self.tree_convert.heading("date", text="更新日時")
        self.tree_convert.column("name", width=270)
        self.tree_convert.column("date", width=160)

        sb_convert = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree_convert.yview)
        self.tree_convert.configure(yscrollcommand=sb_convert.set)
        self.tree_convert.pack(side="left", fill="both", expand=True)
        sb_convert.pack(side="right", fill="y")
        self.tree_convert.bind("<<TreeviewSelect>>", self.on_convert_list_select)

        right_frame = ctk.CTkFrame(pane)
        right_frame.pack(side="right", fill="both", expand=True, pady=0)

        ctk.CTkLabel(right_frame, text="選択中プレビュー", font=(FONT_FAMILY, 15, "bold")).pack(anchor="w", padx=15, pady=(12, 6))
        self.preview_convert_canvas = tk.Canvas(right_frame, bg="#181818", highlightthickness=0)
        self.preview_convert_canvas.pack(fill="both", expand=True, padx=15, pady=5)

        ctrl_frame = ctk.CTkFrame(right_frame, height=140)
        ctrl_frame.pack(fill="x", padx=15, pady=(8, 15))

        q_frame = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        q_frame.pack(fill="x", padx=15, pady=(10, 4))
        self.lbl_quality = ctk.CTkLabel(q_frame, text="画質: 85 【 おすすめ (推奨) 】", font=(FONT_FAMILY, 13, "bold"))
        self.lbl_quality.pack(side="left")

        ctk.CTkButton(q_frame, text="おすすめ (85)", font=(FONT_FAMILY, 11, "bold"), width=90, height=26, fg_color="#2e7d32", hover_color="#1b5e20", command=self.set_recommended_quality).pack(side="right", padx=(10, 0))

        self.slider_quality = ctk.CTkSlider(q_frame, from_=1, to=100, number_of_steps=99, command=self.update_quality_label)
        self.slider_quality.set(85)
        self.slider_quality.pack(side="right", fill="x", expand=True, padx=(15, 0))

        btn_row = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        btn_row.pack(fill="x", padx=15, pady=(6, 4))

        self.btn_convert_run = ctk.CTkButton(btn_row, text="選択したファイルをHEICに変換", height=38, font=(FONT_FAMILY, 13, "bold"), command=self.start_conversion)
        self.btn_convert_run.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self.btn_convert_cancel = ctk.CTkButton(btn_row, text="中止", width=80, height=38, font=(FONT_FAMILY, 13, "bold"), fg_color="#555555", hover_color="#333333", state="disabled", command=self.cancel_conversion)
        self.btn_convert_cancel.pack(side="right")

        self.progress_bar = ctk.CTkProgressBar(ctrl_frame)
        self.progress_bar.set(0)
        self.progress_bar.pack(fill="x", padx=15, pady=(3, 3))

        self.lbl_convert_status = ctk.CTkLabel(ctrl_frame, text="待機中", font=(FONT_FAMILY, 12), text_color="#a0a0a0")
        self.lbl_convert_status.pack(padx=15, pady=(0, 6))

    def setup_compare_tab(self):
        pane = ctk.CTkFrame(self.tab_compare, fg_color="transparent")
        pane.pack(fill="both", expand=True, padx=5, pady=5)

        summary_card = ctk.CTkFrame(pane, height=48, fg_color="#202020", corner_radius=6)
        summary_card.pack(fill="x", padx=0, pady=(0, 8))
        self.lbl_summary = ctk.CTkLabel(summary_card, text="ペア: 0件 | 元合計: 0 MB → HEIC合計: 0 MB (削減率: 0.0%)", font=(FONT_FAMILY, 13, "bold"), text_color="#ffffff")
        self.lbl_summary.pack(side="left", padx=15, pady=10)

        body_frame = ctk.CTkFrame(pane, fg_color="transparent")
        body_frame.pack(fill="both", expand=True)

        left_frame = ctk.CTkFrame(body_frame, width=450)
        left_frame.pack(side="left", fill="both", padx=(0, 10))
        left_frame.pack_propagate(False)

        tree_frame2 = ctk.CTkFrame(left_frame)
        tree_frame2.pack(fill="both", expand=True, padx=5, pady=5)

        self.tree_compare = ttk.Treeview(tree_frame2, columns=("name", "orig_size", "heic_size", "ratio"), show="headings", selectmode="browse")
        self.tree_compare.heading("name", text="ファイル名")
        self.tree_compare.heading("orig_size", text="元容量")
        self.tree_compare.heading("heic_size", text="HEIC")
        self.tree_compare.heading("ratio", text="削減率")
        self.tree_compare.column("name", width=160)
        self.tree_compare.column("orig_size", width=80)
        self.tree_compare.column("heic_size", width=80)
        self.tree_compare.column("ratio", width=70)

        sb_compare = ttk.Scrollbar(tree_frame2, orient="vertical", command=self.tree_compare.yview)
        self.tree_compare.configure(yscrollcommand=sb_compare.set)
        self.tree_compare.pack(side="left", fill="both", expand=True)
        sb_compare.pack(side="right", fill="y")
        self.tree_compare.bind("<<TreeviewSelect>>", self.on_compare_select)

        right_frame = ctk.CTkFrame(body_frame)
        right_frame.pack(side="right", fill="both", expand=True)

        tool_nav = ctk.CTkFrame(right_frame, height=44, fg_color="transparent")
        tool_nav.pack(fill="x", padx=10, pady=5)

        ctk.CTkButton(tool_nav, text="全体表示 (リセット)", font=(FONT_FAMILY, 12), width=130, height=32, command=self.reset_zoom).pack(side="left", padx=5)
        self.lbl_zoom = ctk.CTkLabel(tool_nav, text="拡大率: 100%", font=(FONT_FAMILY, 12), text_color="#c0c0c0")
        self.lbl_zoom.pack(side="left", padx=12)

        self.btn_del_orig = ctk.CTkButton(tool_nav, text="元画像をゴミ箱へ (Del)", font=(FONT_FAMILY, 12, "bold"), fg_color="#c62828", hover_color="#8e0000", height=32, command=self.delete_original)
        self.btn_del_orig.pack(side="right", padx=5)

        self.btn_del_heic = ctk.CTkButton(tool_nav, text="HEICをゴミ箱へ (H)", font=(FONT_FAMILY, 12, "bold"), fg_color="#37474f", hover_color="#212121", height=32, command=self.delete_heic)
        self.btn_del_heic.pack(side="right", padx=5)

        viewers_container = ctk.CTkFrame(right_frame, fg_color="transparent")
        viewers_container.pack(fill="both", expand=True, padx=5, pady=5)

        view_l = ctk.CTkFrame(viewers_container)
        view_l.pack(side="left", fill="both", expand=True, padx=(0, 4))
        self.lbl_view_orig_title = ctk.CTkLabel(view_l, text="元画像 (JPG/PNG)", font=(FONT_FAMILY, 13, "bold"))
        self.lbl_view_orig_title.pack(anchor="w", padx=12, pady=(6, 0))
        self.canvas_orig = tk.Canvas(view_l, bg="#0d0d0d", highlightthickness=0)
        self.canvas_orig.pack(fill="both", expand=True, padx=6, pady=6)

        view_r = ctk.CTkFrame(viewers_container)
        view_r.pack(side="right", fill="both", expand=True, padx=(4, 0))
        self.lbl_view_heic_title = ctk.CTkLabel(view_r, text="HEIC", font=(FONT_FAMILY, 13, "bold"))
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
            ext = os.path.splitext(f)[1].lower()
            if ext in valid_exts:
                path = os.path.join(self.target_dir, f)
                try:
                    mtime = datetime.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M")
                except Exception:
                    mtime = "-"
                self.convert_file_list.append(f)
                self.tree_convert.insert("", "end", iid=f, values=(f, mtime))

    def scan_compare_pairs(self):
        for item in self.tree_compare.get_children():
            self.tree_compare.delete(item)
        self.compare_pairs = []

        try:
            files = os.listdir(self.target_dir)
        except Exception:
            return

        base_map = {}
        for f in files:
            base, ext = os.path.splitext(f)
            ext = ext.lower()
            if ext not in base_map:
                base_map[base] = {}
            base_map[base][ext] = f

        total_orig_bytes = 0
        total_heic_bytes = 0
        pair_count = 0

        for base, exts in sorted(base_map.items()):
            heic_file = exts.get(".heic")
            orig_file = exts.get(".jpg") or exts.get(".jpeg") or exts.get(".png")

            if orig_file and heic_file:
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
                    "base": base,
                    "orig_file": orig_file,
                    "heic_file": heic_file,
                    "orig_size": s_orig,
                    "heic_size": s_heic,
                    "ratio_str": ratio_str
                })

                self.tree_compare.insert("", "end", iid=base, values=(
                    base,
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

    def on_convert_list_select(self, event):
        sel = self.tree_convert.selection()
        if not sel:
            return
        f = sel[0]
        path = os.path.join(self.target_dir, f)
        self.display_convert_preview(path)

    def display_convert_preview(self, path):
        try:
            with Image.open(path) as img:
                img = ImageOps.exif_transpose(img)
                w = self.preview_convert_canvas.winfo_width()
                h = self.preview_convert_canvas.winfo_height()
                if w < 10: w = 300
                if h < 10: h = 300
                img.thumbnail((w, h), Image.Resampling.BILINEAR)
                self.tk_convert_preview = ImageTk.PhotoImage(img)
                self.preview_convert_canvas.delete("all")
                self.preview_convert_canvas.create_image(w // 2, h // 2, image=self.tk_convert_preview, anchor="center")
        except Exception:
            self.preview_convert_canvas.delete("all")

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
        threading.Thread(target=self.run_conversion_worker, args=(list(sel), q), daemon=True).start()

    def cancel_conversion(self):
        if self.is_converting:
            self.cancel_requested = True
            self.lbl_convert_status.configure(text="中断しています...")

    def run_conversion_worker(self, targets, quality):
        total = len(targets)
        success = 0

        for i, filename in enumerate(targets):
            if self.cancel_requested:
                break

            self.lbl_convert_status.configure(text=f"変換中 ({i+1}/{total}): {filename}")
            self.progress_bar.set(i / total)

            in_path = os.path.join(self.target_dir, filename)
            base = os.path.splitext(filename)[0]
            out_path = os.path.join(self.target_dir, base + ".heic")

            try:
                with Image.open(in_path) as img:
                    exif = img.info.get("exif")
                    icc = img.info.get("icc_profile")

                    save_kwargs = {"quality": quality}
                    if exif:
                        save_kwargs["exif"] = exif
                    if icc:
                        save_kwargs["icc_profile"] = icc

                    img.save(out_path, "HEIF", **save_kwargs)
                success += 1
            except Exception as e:
                print(f"Error converting {filename}: {e}", file=sys.stderr)

        self.is_converting = False
        self.btn_convert_run.configure(state="normal")
        self.btn_convert_cancel.configure(state="disabled")

        if self.cancel_requested:
            self.lbl_convert_status.configure(text=f"中断完了: {success}/{total} 件を変換しました")
        else:
            self.progress_bar.set(1.0)
            self.lbl_convert_status.configure(text=f"完了: {success}/{total} 件を変換しました")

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