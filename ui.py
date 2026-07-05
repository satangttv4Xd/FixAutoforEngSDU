# ui.py
# โมดูลหน้าจอ GUI ด้วย Tkinter
# ประกอบด้วย:
#   - ช่องกรอก URL + ปุ่ม Login
#   - ปุ่ม Scan Course (สแกนรายชื่อคลิป)
#   - TreeView แสดง Unit/Episode พร้อม checkbox (☐/☑) + สถานะ
#   - Select All / Unselect All / Hide Completed
#   - ตัวเลือกโหมด (ข้ามที่ Completed / เฉพาะ Not Completed / เรียงลำดับ)
#   - ปุ่ม Start / Stop
#   - Progress Bar + ข้อความ "กำลังเล่น Unit/EP เวลา เหลืออีกกี่คลิป"
#   - Log Console (แสดง log แบบเรียลไทม์)

import tkinter as tk
from tkinter import ttk, messagebox
from concurrent.futures import ThreadPoolExecutor

from browser import Browser
from course_scanner import CourseScanner
from video_player import VideoPlayer
from logger import Logger
import config


class App:
    """คลาสหลักของโปรแกรม GUI"""

    def __init__(self, root):
        self.root = root
        self.root.title("SDU Course Auto Player - ตัวช่วยเรียนออนไลน์")
        self.root.geometry("900x720")
        self.root.minsize(820, 640)

        # ===== ตัวแปรสถานะ =====
        self._stop_requested = False    # ผู้ใช้กด Stop
        self._busy = False              # กำลังทำงาน (scan หรือ play)
        self.browser = None
        self.units = []                 # ข้อมูล Unit/Episode จากการสแกน

        # map: tree item id -> object (Unit หรือ Episode) + ประเภท
        self.item_map = {}
        # map: tree item id -> ติ๊กถูกหรือไม่ (True/False)
        self.checked = {}

        # executor thread เดียวสำหรับทุก browser call (sync_playwright ต้องอยู่บน thread เดิม)
        self._executor = ThreadPoolExecutor(max_workers=1)

        # ===== Logger (ส่ง log ไป console ด้วย) =====
        self.logger = Logger("logs.txt", gui_callback=self._append_log)

        # สร้าง UI
        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ==================================================================
    #  สร้างหน้าตา UI
    # ==================================================================

    def _build_ui(self):
        # ---------- แถวบน: URL + ปุ่ม Login/Scan ----------
        top = tk.Frame(self.root, pady=8, padx=10)
        top.pack(fill="x")

        tk.Label(top, text="URL:", font=("Tahoma", 10)).grid(row=0, column=0, sticky="w")
        self.url_entry = tk.Entry(top, font=("Tahoma", 10), width=60)
        self.url_entry.grid(row=0, column=1, padx=6, sticky="we")
        self.url_entry.insert(0, config.DEFAULT_URL)
        top.columnconfigure(1, weight=1)

        self.login_btn = tk.Button(
            top, text="🔑 Login", font=("Tahoma", 10, "bold"),
            bg="#2196F3", fg="white", width=10, command=self.on_login,
        )
        self.login_btn.grid(row=0, column=2, padx=3)

        self.scan_btn = tk.Button(
            top, text="🔍 Scan Course", font=("Tahoma", 10, "bold"),
            bg="#9C27B0", fg="white", width=14, command=self.on_scan,
        )
        self.scan_btn.grid(row=0, column=3, padx=3)

        # ---------- แถวเครื่องมือ: Select All / ตัวกรอง ----------
        tools = tk.Frame(self.root, padx=10)
        tools.pack(fill="x")

        tk.Button(tools, text="☑ Select All", font=("Tahoma", 9),
                  command=self.select_all).pack(side="left", padx=2)
        tk.Button(tools, text="☐ Unselect All", font=("Tahoma", 9),
                  command=self.unselect_all).pack(side="left", padx=2)

        # ตัวเลือก (checkbox ตัวกรอง)
        self.var_hide_completed = tk.BooleanVar(value=False)
        tk.Checkbutton(tools, text="ซ่อนคลิปที่ Completed", font=("Tahoma", 9),
                       variable=self.var_hide_completed,
                       command=self.refresh_tree).pack(side="left", padx=10)

        self.var_skip_completed = tk.BooleanVar(value=True)
        tk.Checkbutton(tools, text="ข้ามคลิปที่ Completed ตอนเล่น", font=("Tahoma", 9),
                       variable=self.var_skip_completed).pack(side="left", padx=4)

        # ---------- กลาง: TreeView (รายการคลิป) ----------
        mid = tk.Frame(self.root, padx=10, pady=6)
        mid.pack(fill="both", expand=True)

        columns = ("status", "progress")
        self.tree = ttk.Treeview(mid, columns=columns, show="tree headings", height=14)
        self.tree.heading("#0", text="☐ บทเรียน (คลิกที่ช่องเพื่อติ๊กเลือก)")
        self.tree.heading("status", text="สถานะ")
        self.tree.heading("progress", text="ความคืบหน้า")
        self.tree.column("#0", width=460, anchor="w")
        self.tree.column("status", width=130, anchor="center")
        self.tree.column("progress", width=110, anchor="center")

        # แถบเลื่อน
        vsb = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        # สีพื้นหลังตามสถานะ
        self.tree.tag_configure("completed", background="#E8F5E9")   # เขียวอ่อน
        self.tree.tag_configure("inprogress", background="#FFF8E1")  # เหลืองอ่อน
        self.tree.tag_configure("notwatched", background="#FFEBEE")  # แดงอ่อน
        self.tree.tag_configure("unit", font=("Tahoma", 10, "bold"))

        # คลิกที่แถวเพื่อ toggle checkbox
        self.tree.bind("<Button-1>", self._on_tree_click)

        # ---------- ปุ่ม Start / Stop ----------
        ctrl = tk.Frame(self.root, pady=6)
        ctrl.pack(fill="x")
        self.start_btn = tk.Button(
            ctrl, text="▶ Start", font=("Tahoma", 12, "bold"),
            bg="#4CAF50", fg="white", width=14, command=self.on_start,
        )
        self.start_btn.pack(side="left", padx=20)
        self.stop_btn = tk.Button(
            ctrl, text="■ Stop", font=("Tahoma", 12, "bold"),
            bg="#f44336", fg="white", width=14, state="disabled", command=self.on_stop,
        )
        self.stop_btn.pack(side="left")

        # ---------- Progress ----------
        prog = tk.LabelFrame(self.root, text="สถานะการเล่น", font=("Tahoma", 10, "bold"),
                             padx=10, pady=6)
        prog.pack(fill="x", padx=10, pady=4)

        self.now_playing_var = tk.StringVar(value="ยังไม่เริ่มเล่น")
        tk.Label(prog, textvariable=self.now_playing_var, font=("Tahoma", 10, "bold"),
                 fg="#1565C0", anchor="w").pack(fill="x")

        self.time_var = tk.StringVar(value="00:00 / 00:00")
        tk.Label(prog, textvariable=self.time_var, font=("Tahoma", 10),
                 fg="#E65100", anchor="w").pack(fill="x")

        self.progress_bar = ttk.Progressbar(prog, orient="horizontal", mode="determinate",
                                            maximum=100)
        self.progress_bar.pack(fill="x", pady=3)

        self.remaining_var = tk.StringVar(value="")
        tk.Label(prog, textvariable=self.remaining_var, font=("Tahoma", 9),
                 fg="#555555", anchor="w").pack(fill="x")

        # ---------- Log Console ----------
        logf = tk.LabelFrame(self.root, text="Log Console", font=("Tahoma", 10, "bold"),
                             padx=6, pady=4)
        logf.pack(fill="both", expand=False, padx=10, pady=4)

        self.log_text = tk.Text(logf, height=8, font=("Consolas", 8), wrap="none",
                                bg="#1e1e1e", fg="#d4d4d4", state="disabled")
        log_vsb = ttk.Scrollbar(logf, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_vsb.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        log_vsb.pack(side="right", fill="y")

    # ==================================================================
    #  Log Console
    # ==================================================================

    def _append_log(self, line):
        """เพิ่มข้อความลง Log Console (thread-safe)"""
        def _do():
            self.log_text.config(state="normal")
            self.log_text.insert("end", line + "\n")
            self.log_text.see("end")          # เลื่อนลงล่างสุด
            self.log_text.config(state="disabled")
        self.root.after(0, _do)

    # ==================================================================
    #  TreeView + Checkbox
    # ==================================================================

    def _checkbox_prefix(self, item_id):
        """คืนสัญลักษณ์ checkbox ตามสถานะติ๊ก"""
        return "☑ " if self.checked.get(item_id) else "☐ "

    def refresh_tree(self):
        """วาด TreeView ใหม่จากข้อมูล self.units (ใช้กับตัวกรองด้วย)"""
        # ล้างของเดิม
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        self.item_map.clear()

        hide_completed = self.var_hide_completed.get()

        for unit in self.units:
            # ถ้าซ่อน completed และทั้ง Unit completed หมด -> ข้าม Unit
            if hide_completed and unit.all_completed:
                continue

            unit_iid = f"unit_{unit.index}"
            # ใช้ค่า checked เดิมถ้ามี ไม่งั้น default False
            self.checked.setdefault(unit_iid, False)
            self.item_map[unit_iid] = ("unit", unit)

            self.tree.insert(
                "", "end", iid=unit_iid,
                text=self._checkbox_prefix(unit_iid) + unit.name,
                values=("", ""), open=True, tags=("unit",),
            )

            for j, ep in enumerate(unit.episodes):
                # ถ้าซ่อน completed และ EP. นี้ completed -> ข้าม
                if hide_completed and ep.completed:
                    continue

                ep_iid = f"ep_{unit.index}_{j}"
                # default: ติ๊ก EP. ที่ยังไม่ completed ให้อัตโนมัติ
                if ep_iid not in self.checked:
                    self.checked[ep_iid] = not ep.completed
                self.item_map[ep_iid] = ("episode", ep)

                # เลือก tag สีตามสถานะ
                if ep.completed:
                    tag = "completed"
                elif ep.watched > 0:
                    tag = "inprogress"
                else:
                    tag = "notwatched"

                self.tree.insert(
                    unit_iid, "end", iid=ep_iid,
                    text=self._checkbox_prefix(ep_iid) + ep.short_name,
                    values=(ep.status_text, ep.progress_str),
                    tags=(tag,),
                )

    def _on_tree_click(self, event):
        """คลิกที่แถว -> toggle checkbox"""
        # หาแถวที่คลิก
        item_id = self.tree.identify_row(event.y)
        if not item_id:
            return
        # toggle เฉพาะเมื่อคลิกที่คอลัมน์แรก (#0) ซึ่งมี checkbox
        region = self.tree.identify_region(event.x, event.y)
        if region not in ("tree", "text"):
            return

        self._toggle_item(item_id)

    def _toggle_item(self, item_id):
        """สลับสถานะติ๊ก พร้อมจัดการ parent/child"""
        new_val = not self.checked.get(item_id, False)
        self.checked[item_id] = new_val

        kind, _ = self.item_map.get(item_id, (None, None))

        # ถ้าติ๊กที่ Unit -> ติ๊ก/เอาออกทุก Episode ข้างใน
        if kind == "unit":
            for child in self.tree.get_children(item_id):
                self.checked[child] = new_val
                self._update_item_text(child)

        # อัปเดตข้อความ checkbox ของตัวเอง
        self._update_item_text(item_id)

        # ถ้าติ๊กที่ Episode -> อัปเดตสถานะ Unit แม่ (ติ๊กครบ = ติ๊ก Unit)
        if kind == "episode":
            parent = self.tree.parent(item_id)
            if parent:
                children = self.tree.get_children(parent)
                all_checked = all(self.checked.get(c) for c in children)
                self.checked[parent] = all_checked
                self._update_item_text(parent)

    def _update_item_text(self, item_id):
        """อัปเดตข้อความ (checkbox prefix) ของแถว"""
        kind, obj = self.item_map.get(item_id, (None, None))
        if kind == "unit":
            label = obj.name
        elif kind == "episode":
            label = obj.short_name
        else:
            return
        self.tree.item(item_id, text=self._checkbox_prefix(item_id) + label)

    def select_all(self):
        """ติ๊กทุกแถว"""
        for iid in self.item_map:
            self.checked[iid] = True
            self._update_item_text(iid)

    def unselect_all(self):
        """เอาติ๊กออกทุกแถว"""
        for iid in self.item_map:
            self.checked[iid] = False
            self._update_item_text(iid)

    def _get_selected_episodes(self):
        """
        คืนรายการ Episode ที่ถูกติ๊กไว้ (เรียงตาม Unit -> EP.)
        พร้อมใช้ตัวกรอง 'ข้ามคลิปที่ Completed ตอนเล่น'
        คืนค่า list ของ (unit, episode)
        """
        skip_completed = self.var_skip_completed.get()
        result = []
        for unit in self.units:
            for j, ep in enumerate(unit.episodes):
                ep_iid = f"ep_{unit.index}_{j}"
                if not self.checked.get(ep_iid):
                    continue
                if skip_completed and ep.completed:
                    continue
                result.append((unit, ep))
        return result

    # ==================================================================
    #  ปุ่ม Login
    # ==================================================================

    def on_login(self):
        """เปิด browser + ล็อกอิน (ทำใน thread แยก)"""
        if self._busy:
            return
        url = self.url_entry.get().strip()
        if not url.startswith("http"):
            messagebox.showwarning("คำเตือน", "กรุณากรอก URL ให้ถูกต้อง")
            return

        self._set_busy(True)
        self._stop_requested = False
        self._executor.submit(self._login_worker, url)

    def _login_worker(self, url):
        try:
            if self.browser is None:
                self.browser = Browser(headless=False, logger=self.logger)
                self.browser.start()
                self.logger.log_info("เปิด Browser สำเร็จ")

            self._set_status("กำลังเปิดเว็บ + ล็อกอิน...")
            self.browser.goto(url)
            import time
            time.sleep(config.PAGE_LOAD_WAIT)
            ok = self.browser.auto_login(config.USERNAME, config.PASSWORD)
            time.sleep(config.LOGIN_WAIT)
            if ok:
                self._set_status("ล็อกอินสำเร็จ - กด Scan Course เพื่ออ่านรายชื่อคลิป")
                self.logger.log_info("ล็อกอินสำเร็จ")
            else:
                self._set_status("ล็อกอินอาจไม่สมบูรณ์ - ลอง Scan ดู หรือเช็ค config")
        except Exception as e:
            self.logger.log_error(f"ล็อกอินผิดพลาด: {e}")
        finally:
            self._set_busy(False)

    # ==================================================================
    #  ปุ่ม Scan Course
    # ==================================================================

    def on_scan(self):
        """สแกนรายชื่อคลิป (ทำใน thread แยก)"""
        if self._busy:
            return
        url = self.url_entry.get().strip()
        if not url.startswith("http"):
            messagebox.showwarning("คำเตือน", "กรุณากรอก URL ให้ถูกต้อง")
            return

        self._set_busy(True)
        self._stop_requested = False
        self._executor.submit(self._scan_worker, url)

    def _scan_worker(self, url):
        try:
            import time
            # เปิด browser ถ้ายังไม่เปิด + ล็อกอิน
            if self.browser is None:
                self.browser = Browser(headless=False, logger=self.logger)
                self.browser.start()
                self.logger.log_info("เปิด Browser สำเร็จ")
                self._set_status("กำลังเปิดเว็บ + ล็อกอิน...")
                self.browser.goto(url)
                time.sleep(config.PAGE_LOAD_WAIT)
                self.browser.auto_login(config.USERNAME, config.PASSWORD)
                time.sleep(config.LOGIN_WAIT)

            self._set_status("กำลังสแกนรายชื่อคลิป...")
            scanner = CourseScanner(self.browser, self.logger,
                                    stop_flag=lambda: self._stop_requested)
            units = scanner.scan()

            # เก็บผล + วาด tree (ทำใน main thread)
            self.units = units
            self.checked.clear()
            self.root.after(0, self.refresh_tree)

            total_ep = sum(len(u.episodes) for u in units)
            done_ep = sum(1 for u in units for e in u.episodes if e.completed)
            self._set_status(f"สแกนเสร็จ: {len(units)} Unit, {total_ep} คลิป "
                             f"(ดูจบแล้ว {done_ep} คลิป)")
        except Exception as e:
            self.logger.log_error(f"สแกนผิดพลาด: {e}")
            self._set_status(f"สแกนผิดพลาด: {e}")
        finally:
            self._set_busy(False)

    # ==================================================================
    #  ปุ่ม Start / Stop
    # ==================================================================

    def on_start(self):
        """เริ่มเล่นคลิปที่เลือกไว้ (ทำใน thread แยก)"""
        if self._busy:
            return

        selected = self._get_selected_episodes()
        if not selected:
            messagebox.showinfo("ไม่มีคลิปที่เลือก",
                                "กรุณา Scan Course แล้วติ๊กเลือกคลิปที่ต้องการดูก่อน")
            return

        self._set_busy(True)
        self._stop_requested = False
        self._executor.submit(self._play_worker, selected)

    def _play_worker(self, selected):
        """เล่นคลิปที่เลือกทีละตัวจนครบ"""
        try:
            import time
            player = VideoPlayer(self.browser, self.logger,
                                 status_callback=self._on_play_status,
                                 stop_flag=lambda: self._stop_requested)

            total = len(selected)
            self.logger.log_info(f"===== เริ่มเล่น {total} คลิปที่เลือก =====")

            for idx, (unit, ep) in enumerate(selected):
                if self._stop_requested:
                    break

                remaining = total - idx
                self._set_now_playing(unit.name, ep.short_name, remaining)
                self.logger.log_info(f"--- [{idx+1}/{total}] {unit.name} | {ep.short_name} ---")

                # คลิกเปิดคลิปนี้: ต้องเปิด Unit ก่อน แล้วคลิก EP.
                if not self._open_episode(unit, ep):
                    self.logger.log_error(f"เปิดคลิป {ep.short_name} ไม่สำเร็จ - ข้าม")
                    continue

                # หาวิดีโอแล้วเล่นจนจบ
                if player.find_video():
                    result = player.play_until_end(unit.name, ep.short_name)
                    if result == 'stopped':
                        break
                else:
                    self.logger.log_error(f"{ep.short_name} ไม่พบวิดีโอ")

            if self._stop_requested:
                self._set_status("หยุดการเล่นแล้ว")
            else:
                self._set_status("เล่นครบทุกคลิปที่เลือกแล้ว! 🎉")
                self.logger.log_info("===== เล่นครบทุกคลิปที่เลือกแล้ว =====")
        except Exception as e:
            self.logger.log_error(f"เล่นวิดีโอผิดพลาด: {e}")
            self._set_status(f"ผิดพลาด: {e}")
        finally:
            self._set_busy(False)

    def _open_episode(self, unit, ep):
        """
        เปิดคลิป EP. ที่ต้องการ: เปิด dropdown Unit -> คลิกลิงก์ EP.
        คืนค่า True ถ้าคลิกสำเร็จ
        """
        import time
        import re
        page = self.browser.page

        def _find_ep_element():
            """คืน element ของ EP. ที่ต้องการถ้ามองเห็นอยู่ มิฉะนั้นคืน None"""
            ep_loc = page.locator("text=/EP\\.\\s*\\d+/i")
            for i in range(ep_loc.count()):
                el = ep_loc.nth(i)
                try:
                    if not el.is_visible():
                        continue
                    t = el.inner_text().strip()
                    if t == ep.text or ep.short_name.replace(" ", "") in t.replace(" ", ""):
                        return el
                except Exception:
                    continue
            return None

        def _click_unit_header():
            """คลิก header ของ Unit เพื่อ toggle dropdown คืน True ถ้าเจอ"""
            unit_loc = page.locator("text=/Unit\\s*\\d+/i")
            for i in range(unit_loc.count()):
                el = unit_loc.nth(i)
                try:
                    if not el.is_visible():
                        continue
                    t = el.inner_text().strip()
                    if len(t) > 80:
                        continue
                    m = re.search(r'Unit\s*(\d+)', t, re.IGNORECASE)
                    if m and int(m.group(1)) == unit.index:
                        el.scroll_into_view_if_needed(timeout=5000)
                        el.click(timeout=5000)
                        return True
                except Exception:
                    continue
            return False

        try:
            # 1) ถ้า EP. มองเห็นอยู่แล้ว ข้ามการคลิก Unit (ป้องกัน toggle ปิด)
            ep_el = _find_ep_element()
            if ep_el is None:
                # EP. ยังไม่เห็น -> คลิก Unit เพื่อขยาย dropdown
                _click_unit_header()
                time.sleep(1.2)
                ep_el = _find_ep_element()

            if ep_el is None:
                # คลิกแล้วยังไม่เห็น = toggle ปิดไป -> คลิกอีกรอบเพื่อเปิด
                _click_unit_header()
                time.sleep(1.2)
                ep_el = _find_ep_element()

            if ep_el is None:
                return False

            # 2) คลิกลิงก์ EP.
            ep_el.scroll_into_view_if_needed(timeout=5000)
            ep_el.click(timeout=5000)
            self.logger.log_info(f"คลิกเปิด {ep.short_name}")
            try:
                page.wait_for_load_state("networkidle", timeout=20000)
            except Exception:
                pass
            time.sleep(config.PAGE_LOAD_WAIT)
            return True

        except Exception as e:
            self.logger.log_error(f"เปิดคลิปผิดพลาด: {e}")
            return False

    def on_stop(self):
        """กด Stop -> ตั้ง flag ให้หยุด"""
        self._stop_requested = True
        self._set_status("กำลังหยุด... กรุณารอสักครู่")
        self.stop_btn.config(state="disabled")
        self.logger.log_info("ผู้ใช้กดปุ่ม Stop")

    # ==================================================================
    #  callback อัปเดตสถานะ (จาก worker thread)
    # ==================================================================

    def _on_play_status(self, status=None, time_str=None, percent=None, **kw):
        """รับสถานะจาก VideoPlayer มาอัปเดต Progress"""
        def _do():
            if time_str is not None:
                self.time_var.set(time_str)
            if percent is not None:
                self.progress_bar["value"] = percent
        self.root.after(0, _do)

    def _set_now_playing(self, unit_name, ep_name, remaining):
        """อัปเดตข้อความ 'กำลังเล่น Unit/EP' + เหลืออีกกี่คลิป"""
        def _do():
            self.now_playing_var.set(f"กำลังเล่น:  {unit_name}  |  {ep_name}")
            self.remaining_var.set(f"เหลืออีก {remaining} คลิป")
            self.progress_bar["value"] = 0
        self.root.after(0, _do)

    def _set_status(self, text):
        """อัปเดตข้อความสถานะหลัก (ใช้ now_playing line)"""
        self.root.after(0, lambda: self.now_playing_var.set(text))

    def _set_busy(self, busy):
        """ปรับสถานะปุ่มเมื่อกำลังทำงาน/ว่าง"""
        self._busy = busy
        def _do():
            state = "disabled" if busy else "normal"
            self.login_btn.config(state=state)
            self.scan_btn.config(state=state)
            self.start_btn.config(state=state)
            # Stop เปิดเฉพาะตอน busy
            self.stop_btn.config(state="normal" if busy else "disabled")
        self.root.after(0, _do)

    # ==================================================================
    #  ปิดโปรแกรม
    # ==================================================================

    def on_close(self):
        if self._busy:
            if not messagebox.askokcancel("ออกจากโปรแกรม",
                                          "โปรแกรมกำลังทำงานอยู่ ต้องการออกจริงหรือไม่?"):
                return
        self._stop_requested = True
        self._executor.shutdown(wait=False)
        if self.browser:
            try:
                self.browser.stop()
            except Exception:
                pass
        self.root.destroy()


def main():
    """ฟังก์ชันเริ่มต้นโปรแกรม"""
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
