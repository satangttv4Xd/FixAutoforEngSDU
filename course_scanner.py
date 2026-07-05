# course_scanner.py
# โมดูลสำหรับ "สแกน" รายชื่อบทเรียนจากหน้าเว็บ
# หน้าที่:
#   - อ่านรายการ Unit ทั้งหมด (แถบสีเขียว)
#   - เปิดแต่ละ Unit อ่านรายการ Episode ข้างใน
#   - อ่านสถานะการดู (X/Y) ของแต่ละ EP. แล้วระบุว่า Completed หรือไม่
#   - คืนข้อมูลเป็นโครงสร้างให้ UI เอาไปแสดงเป็น TreeView พร้อม checkbox

import re     # ใช้ดึงตัวเลข (X/Y) และเลข Unit/EP. จากข้อความ
import time   # หน่วงเวลา


class Episode:
    """ข้อมูลของ 1 Episode (คลิปย่อย)"""

    def __init__(self, unit_index, ep_text, watched, total):
        self.unit_index = unit_index   # อยู่ใน Unit ลำดับที่เท่าไหร่
        self.text = ep_text            # ข้อความเต็มบนลิงก์ EP.
        self.watched = watched         # ตัวเลขซ้าย (ดูไปแล้วกี่ครั้ง/นาที)
        self.total = total             # ตัวเลขขวา (ทั้งหมด)

        # คำนวณสถานะ: ถ้า watched >= total และ total > 0 = ดูจบแล้ว
        self.completed = (total > 0 and watched >= total)

    @property
    def status_text(self):
        """ข้อความสถานะสำหรับแสดงผล"""
        if self.completed:
            return "✅ Completed"
        elif self.watched > 0:
            return "🟡 In Progress"
        else:
            return "🔴 Not Watched"

    @property
    def short_name(self):
        """ดึงชื่อสั้น เช่น 'EP.1' จากข้อความเต็ม"""
        m = re.search(r'EP\.\s*\d+', self.text, re.IGNORECASE)
        return m.group(0).replace(" ", "") if m else self.text[:20]

    @property
    def progress_str(self):
        """ข้อความความคืบหน้า เช่น '(28/30)'"""
        return f"({self.watched}/{self.total})"


class Unit:
    """ข้อมูลของ 1 Unit (มี Episode หลายตัว)"""

    def __init__(self, index, name):
        self.index = index       # ลำดับ Unit (1, 2, 3, ...)
        self.name = name         # ชื่อ Unit เช่น 'Unit 1 : Meet A Rock Star'
        self.episodes = []       # รายการ Episode ข้างใน

    @property
    def all_completed(self):
        """True ถ้าทุก EP. ใน Unit นี้ดูจบหมดแล้ว"""
        return len(self.episodes) > 0 and all(ep.completed for ep in self.episodes)


class CourseScanner:
    """คลาสสำหรับสแกนรายชื่อบทเรียนจากหน้าเว็บ"""

    def __init__(self, browser, logger, stop_flag=None):
        self.browser = browser
        self.logger = logger
        self.stop_flag = stop_flag

    def _should_stop(self):
        """เช็คว่าผู้ใช้กด Stop หรือยัง"""
        return self.stop_flag() if self.stop_flag else False

    # ---------- ดึงรายการ Unit ----------

    def _get_unit_elements(self):
        """
        ดึง element ของแถบ Unit จริง ๆ (กรองย่อหน้าบรรยายออก)
        คืนค่า list ของ dict: {'number': เลข Unit, 'name': ชื่อ, 'locator': element}
        """
        page = self.browser.page
        units = []
        seen = set()
        try:
            locator = page.locator("text=/Unit\\s*\\d+/i")
            count = locator.count()
            for i in range(count):
                el = locator.nth(i)
                try:
                    if not el.is_visible():
                        continue
                    text = el.inner_text().strip()

                    # ===== กรองย่อหน้าบรรยายหลักสูตร (Unit ผีหลอก) ออก =====
                    # แถบ Unit จริงเป็นข้อความสั้น เช่น "Unit 1: Meet A Rock Star"
                    if len(text) > 80:
                        continue
                    # ต้องขึ้นต้นด้วย "Unit" จริง
                    if not re.match(r'^\s*Unit\s*\d+', text, re.IGNORECASE):
                        continue
                    # ต้องมีเลข Unit เดียว (ถ้าหลายเลข = ย่อหน้ารวม)
                    nums = re.findall(r'Unit\s*\d+', text, re.IGNORECASE)
                    if len(nums) > 1:
                        continue

                    # ดึงเลข Unit
                    m = re.search(r'Unit\s*(\d+)', text, re.IGNORECASE)
                    if not m:
                        continue
                    unit_num = int(m.group(1))

                    if unit_num in seen:
                        continue
                    seen.add(unit_num)

                    units.append({"number": unit_num, "name": text, "locator": el})
                except Exception:
                    continue
        except Exception as e:
            self.logger.log_error(f"ดึงรายการ Unit ผิดพลาด: {e}")

        # เรียงตามเลข Unit
        units.sort(key=lambda u: u["number"])
        return units

    def _find_unit_locator(self, unit_num):
        """หา element ของ Unit ที่มีเลขตรงกับ unit_num (ดึงสดจากหน้า)"""
        for u in self._get_unit_elements():
            if u["number"] == unit_num:
                return u["locator"]
        return None

    def _expand_unit(self, locator):
        """คลิกเปิด dropdown ของ Unit แล้วรอให้ EP. แสดง"""
        try:
            locator.scroll_into_view_if_needed(timeout=5000)
            locator.click(timeout=5000)
            # รอ EP. ปรากฏ (สูงสุด 5 วินาที)
            for _ in range(10):
                time.sleep(0.5)
                if len(self._get_episode_elements()) > 0:
                    return True
            return True
        except Exception as e:
            self.logger.log_error(f"เปิด Unit ไม่สำเร็จ: {e}")
            return False

    # ---------- ดึงรายการ Episode ----------

    def _get_episode_elements(self):
        """
        ดึง element ของลิงก์ EP. ที่แสดงอยู่ตอนนี้ (จาก Unit ที่เปิดอยู่)
        คืนค่า list ของ dict: {'text': ข้อความ, 'locator': element}
        """
        page = self.browser.page
        episodes = []
        seen = set()
        try:
            locator = page.locator("text=/EP\\.\\s*\\d+/i")
            count = locator.count()
            for i in range(count):
                el = locator.nth(i)
                try:
                    if not el.is_visible():
                        continue
                    text = el.inner_text().strip()

                    # กรองให้เหลือเฉพาะลิงก์ EP. จริง
                    if not re.search(r'EP\.\s*\d+', text, re.IGNORECASE):
                        continue
                    if len(text) > 120:
                        continue
                    ep_matches = re.findall(r'EP\.\s*\d+', text, re.IGNORECASE)
                    if len(ep_matches) != 1:
                        continue

                    # ถ้าข้อความ EP. ไม่มีตัวเลข (X/Y) ลอง traverse ขึ้น DOM
                    # หาก container หรือ element แม่มีตัวเลขนั้น
                    if not re.search(r'\(\d+\s*/\s*\d+\)', text):
                        try:
                            full_text = el.evaluate("""el => {
                                let node = el;
                                for (let i = 0; i < 6; i++) {
                                    let t = (node.innerText || '').trim();
                                    if (/\\(\\d+\\s*\\/\\s*\\d+\\)/.test(t) && t.length <= 150) {
                                        return t;
                                    }
                                    if (!node.parentElement) break;
                                    node = node.parentElement;
                                }
                                return '';
                            }""").strip()
                            if (full_text
                                    and re.search(r'EP\.\s*\d+', full_text, re.IGNORECASE)
                                    and re.search(r'\(\d+\s*/\s*\d+\)', full_text)):
                                text = full_text
                        except Exception:
                            pass

                    if text in seen:
                        continue
                    seen.add(text)

                    episodes.append({"text": text, "locator": el})
                except Exception:
                    continue
        except Exception as e:
            self.logger.log_error(f"ดึงรายการ EP. ผิดพลาด: {e}")
        return episodes

    def _parse_progress(self, ep_text):
        """
        ดึงตัวเลข (X/Y) จากข้อความ EP.
        เช่น 'EP.1 เข้าชม (28/30)' → (28, 30)
        ถ้าไม่เจอ คืน (0, 0)
        """
        m = re.search(r'\((\d+)\s*/\s*(\d+)\)', ep_text)
        if m:
            return int(m.group(1)), int(m.group(2))
        return 0, 0

    # ---------- ฟังก์ชันหลัก: สแกนทั้งคอร์ส ----------

    def scan(self):
        """
        สแกนรายชื่อ Unit และ Episode ทั้งหมด พร้อมสถานะการดู
        คืนค่า list ของ object Unit (แต่ละตัวมี episodes ข้างใน)
        """
        self.logger.log_info("===== เริ่มสแกนคอร์ส =====")
        result = []

        # ดึงรายการ Unit ทั้งหมดก่อน
        unit_elements = self._get_unit_elements()
        unit_numbers = [u["number"] for u in unit_elements]
        self.logger.log_info(f"พบ Unit ทั้งหมด {len(unit_numbers)} หน่วย: {unit_numbers}")

        if not unit_numbers:
            self.logger.log_info("ไม่พบ Unit - อาจยังไม่ได้ล็อกอิน หรือหน้าไม่ถูกต้อง")
            return result

        # วนสแกนทีละ Unit (อ้างด้วยเลข Unit เพื่อความแม่นยำ)
        for unit_num in unit_numbers:
            if self._should_stop():
                self.logger.log_info("ผู้ใช้สั่งหยุดระหว่างสแกน")
                break

            # หา element ของ Unit นี้ (ดึงสดทุกครั้ง)
            locator = self._find_unit_locator(unit_num)
            if locator is None:
                continue

            unit_name = "Unit ?"
            try:
                unit_name = locator.inner_text().strip()
            except Exception:
                pass

            self.logger.log_info(f"สแกน {unit_name}")
            unit_obj = Unit(unit_num, unit_name)

            # เปิด dropdown อ่าน EP.
            self._expand_unit(locator)
            ep_elements = self._get_episode_elements()

            # สร้าง object Episode จากแต่ละลิงก์
            for ep in ep_elements:
                watched, total = self._parse_progress(ep["text"])
                ep_obj = Episode(unit_num, ep["text"], watched, total)
                unit_obj.episodes.append(ep_obj)
                self.logger.log_info(
                    f"  {ep_obj.short_name} {ep_obj.progress_str} → {ep_obj.status_text}"
                )

            result.append(unit_obj)

            # ปิด dropdown กลับ (คลิกซ้ำ) เพื่อไม่ให้รก ตอนเปิด Unit ถัดไป
            try:
                locator.click(timeout=3000)
                time.sleep(0.3)
            except Exception:
                pass

        self.logger.log_info("===== สแกนคอร์สเสร็จสิ้น =====")
        return result
