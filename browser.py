# browser.py
# โมดูลสำหรับจัดการ Browser ด้วย Playwright (ใช้ Chromium)
# ทำหน้าที่: เปิด browser, เปิด URL, ล็อกอินอัตโนมัติ, ปิด browser

from playwright.sync_api import sync_playwright  # นำเข้า Playwright แบบ synchronous
import config  # นำเข้าไฟล์ตั้งค่า (username/password/selectors)


class Browser:
    """คลาสสำหรับควบคุม Chromium Browser ผ่าน Playwright"""

    def __init__(self, headless=False, logger=None):
        # headless=False = เปิด browser แบบเห็นหน้าจอ
        self.headless = headless
        self.logger = logger     # object Logger (อาจเป็น None)
        self._playwright = None  # instance ของ playwright
        self._browser = None     # instance ของ browser
        self.context = None      # context (โปรไฟล์ browser)
        self.page = None         # page (แท็บที่ใช้งาน)

    def _log(self, msg):
        """บันทึก log ถ้ามี logger"""
        if self.logger:
            self.logger.log_info(msg)

    def start(self):
        """เริ่มต้น Playwright และเปิด Chromium Browser"""
        # เริ่มต้น Playwright engine
        self._playwright = sync_playwright().start()

        # เปิด Chromium browser แบบเห็นหน้าจอ + หน้าต่างใหญ่
        self._browser = self._playwright.chromium.launch(
            headless=self.headless,
            args=[
                "--start-maximized",          # เปิดหน้าต่างเต็มจอ
                "--disable-popup-blocking",   # ปิดการบล็อก popup
            ],
        )

        # สร้าง context โดยใช้ขนาดหน้าต่างจริง (ไม่กำหนด viewport)
        self.context = self._browser.new_context(no_viewport=True)

        # สร้างแท็บแรก
        self.page = self.context.new_page()

        # ป้องกันการเปิดแท็บใหม่: ปิดแท็บใหม่ทันทีเพื่อคงอยู่แท็บเดิม
        self.context.on("page", self._on_new_page)

        return self.page

    def _on_new_page(self, new_page):
        """callback เมื่อมีแท็บใหม่ถูกเปิด - ปิดแท็บใหม่เพื่อคงอยู่แท็บเดิม"""
        if new_page != self.page:
            try:
                new_page.close()
                self._log("ตรวจพบการเปิดแท็บใหม่ -> ปิดอัตโนมัติ (คงอยู่แท็บเดิม)")
            except Exception:
                pass

    def goto(self, url):
        """เปิด URL ที่กำหนดในแท็บปัจจุบัน"""
        self.page.goto(url, wait_until="domcontentloaded", timeout=60000)

    # ---------- ล็อกอินอัตโนมัติ ----------

    def auto_login(self, username, password):
        """
        ล็อกอินอัตโนมัติ: เติม Username/Password แล้วกดปุ่ม Login
        คืนค่า True ถ้าทำขั้นตอนล็อกอินสำเร็จ, False ถ้าหาฟอร์มไม่เจอ

        *** แก้ปัญหา "โปรแกรมไวเกินจนไม่กรอกรหัส" ***
        - รอให้ช่องกรอกปรากฏจริงก่อนพิมพ์ (ไม่ใช่แค่หน่วงเวลาคงที่)
        - พิมพ์ทีละตัวอักษรช้า ๆ (เลียนแบบคนพิมพ์ ให้เว็บจับค่าได้)
        - ตรวจสอบว่ากรอกค่าเข้าไปจริงก่อนกดปุ่ม
        """
        page = self.page

        # รอให้หน้าโหลดนิ่งก่อน (กันกรณีหน้ายังโหลดฟอร์มไม่เสร็จ)
        try:
            page.wait_for_load_state("networkidle", timeout=20000)
        except Exception:
            pass

        # --- หาช่อง Username (รอจนปรากฏจริง) แล้วพิมพ์ค่า ---
        filled_user = self._fill_field_robust(
            config.LOGIN_USERNAME_SELECTORS, username, "Username"
        )

        # --- หาช่อง Password แล้วพิมพ์ค่า ---
        filled_pass = self._fill_field_robust(
            config.LOGIN_PASSWORD_SELECTORS, password, "Password"
        )

        # ถ้าหาช่องกรอกไม่เจอเลย แสดงว่าอาจล็อกอินอยู่แล้ว หรือไม่ใช่หน้าล็อกอิน
        if not filled_user and not filled_pass:
            self._log("ไม่พบฟอร์มล็อกอิน - อาจล็อกอินอยู่แล้ว ข้ามขั้นตอนนี้")
            return False

        # ถ้ากรอกได้ไม่ครบ (เช่น เจอ user แต่ไม่เจอ pass) เตือนไว้ใน log
        if not filled_user:
            self._log("⚠️ กรอกช่อง Username ไม่สำเร็จ - ยังไม่กดปุ่ม Login")
        if not filled_pass:
            self._log("⚠️ กรอกช่อง Password ไม่สำเร็จ - ยังไม่กดปุ่ม Login")

        # ⭐ สำคัญ: กดปุ่ม Login ก็ต่อเมื่อกรอกครบทั้งสองช่องแล้วเท่านั้น
        # ป้องกันการกดล็อกอินตอนช่องยังว่าง (ต้นเหตุของปัญหา)
        if not (filled_user and filled_pass):
            self._log("ไม่กดปุ่ม Login เพราะกรอกข้อมูลไม่ครบ")
            return False

        # หน่วงเล็กน้อยให้เว็บประมวลผลค่าที่กรอก (validation ฝั่ง client)
        page.wait_for_timeout(500)

        # --- หาปุ่ม Login แล้วคลิก ---
        clicked = False
        for selector in config.LOGIN_BUTTON_SELECTORS:
            try:
                btn = page.locator(selector)
                if btn.count() > 0 and btn.first.is_visible():
                    btn.first.click(timeout=5000)
                    clicked = True
                    self._log("คลิกปุ่ม Login สำเร็จ")
                    break
            except Exception:
                continue

        # ถ้าหาปุ่มไม่เจอ ลองกด Enter ในช่อง password แทน
        if not clicked:
            try:
                page.keyboard.press("Enter")
                self._log("ไม่พบปุ่ม Login -> กด Enter แทน")
                clicked = True
            except Exception:
                pass

        # รอให้หน้าหลังล็อกอินโหลด
        try:
            page.wait_for_load_state("networkidle", timeout=30000)
        except Exception:
            try:
                page.wait_for_load_state("domcontentloaded", timeout=15000)
            except Exception:
                pass

        return clicked

    def _fill_field_robust(self, selectors, value, field_name):
        """
        กรอกช่องแบบทนทาน (robust) แก้ปัญหาโปรแกรมเร็วเกินจนไม่กรอกค่า:
        1. วนหา selector ทีละตัว
        2. รอให้ช่องนั้นปรากฏและพร้อมใช้งานจริง (wait_for)
        3. คลิกที่ช่องก่อน แล้วพิมพ์ทีละตัวอักษรช้า ๆ (type ไม่ใช่ fill)
        4. ตรวจสอบว่าค่าเข้าไปจริง ถ้าไม่ลองใหม่ด้วย fill
        คืนค่า True ถ้ากรอกค่าเข้าไปได้จริง
        """
        page = self.page
        for selector in selectors:
            try:
                field = page.locator(selector).first

                # รอให้ช่องนี้ปรากฏจริงในหน้า (สูงสุด 10 วินาที)
                # ถ้า selector นี้ไม่มีในหน้า จะ timeout แล้วข้ามไป selector ถัดไป
                field.wait_for(state="visible", timeout=10000)

                # คลิกที่ช่องเพื่อโฟกัส (บางเว็บต้องโฟกัสก่อนถึงรับค่า)
                field.click(timeout=5000)

                # เคลียร์ค่าเดิมในช่องก่อน (กันมีค่าค้าง)
                field.fill("")

                # พิมพ์ทีละตัวอักษร ช้า ๆ (delay 80 ms ต่อตัว)
                # วิธีนี้เลียนแบบการพิมพ์ของคนจริง ทำให้ JavaScript
                # ของเว็บจับ event การพิมพ์ได้ครบ (สำคัญกับเว็บที่ใช้ React/Vue)
                field.type(value, delay=80)

                # ตรวจสอบว่าค่าเข้าไปจริงหรือไม่
                actual = field.input_value()
                if actual == value:
                    self._log(f"กรอกช่อง {field_name} สำเร็จ (พิมพ์ทีละตัว)")
                    return True
                else:
                    # ถ้าพิมพ์แล้วค่าไม่ตรง ลองวิธี fill ตรง ๆ อีกครั้ง
                    field.fill(value)
                    page.wait_for_timeout(200)
                    if field.input_value() == value:
                        self._log(f"กรอกช่อง {field_name} สำเร็จ (วิธีสำรอง fill)")
                        return True
            except Exception:
                # selector นี้ใช้ไม่ได้ ลองตัวถัดไป
                continue
        return False

    # ---------- ฟังก์ชันทั่วไป ----------

    def get_current_url(self):
        """ดึง URL ปัจจุบัน"""
        return self.page.url

    def get_title(self):
        """ดึง title ของหน้าปัจจุบัน"""
        try:
            return self.page.title()
        except Exception:
            return "ไม่ทราบชื่อหน้า"

    def stop(self):
        """ปิด Browser และ Playwright ทั้งหมด"""
        try:
            if self.context:
                self.context.close()
        except Exception:
            pass
        try:
            if self._browser:
                self._browser.close()
        except Exception:
            pass
        try:
            if self._playwright:
                self._playwright.stop()
        except Exception:
            pass
