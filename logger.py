# logger.py
# โมดูลสำหรับบันทึก Log ลงไฟล์ logs.txt
# บันทึก: เวลาเริ่ม, เวลาจบ, Unit, Episode, URL, สถานะ Success/Failed
#
# พิเศษ: รองรับการส่ง log ไปแสดงบน "Log Console" ใน GUI ด้วย
#        ผ่าน gui_callback (ฟังก์ชันที่ส่งข้อความกลับไป UI)

import datetime  # ดึงวันที่และเวลาปัจจุบัน
import os        # จัดการ path ของไฟล์


class Logger:
    """คลาสจัดการการเขียน Log ทั้งลงไฟล์และส่งไปแสดงบน GUI"""

    def __init__(self, log_file="logs.txt", gui_callback=None):
        # path ไฟล์ log (อยู่โฟลเดอร์เดียวกับที่รันโปรแกรม)
        self.log_file = os.path.join(os.getcwd(), log_file)
        # ฟังก์ชันส่ง log ไปแสดงบน GUI (อาจเป็น None ถ้าไม่ใช้ GUI)
        self.gui_callback = gui_callback

    def set_gui_callback(self, callback):
        """ตั้งค่าฟังก์ชันสำหรับส่ง log ไปแสดงบน GUI ภายหลังได้"""
        self.gui_callback = callback

    def _write(self, level, message):
        """เขียนข้อความลงไฟล์ + ส่งไป GUI (มี timestamp นำหน้า)"""
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{timestamp}] {level:6} | {message}"

        # 1) เขียนลงไฟล์ (append, utf-8 รองรับภาษาไทย)
        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass  # ถ้าเขียนไฟล์ไม่ได้ ก็ไม่ให้โปรแกรมหยุด

        # 2) ส่งไปแสดงบน GUI Log Console (ถ้ามี callback)
        if self.gui_callback:
            try:
                self.gui_callback(line)
            except Exception:
                pass

    def log_start(self, unit, episode, url):
        """บันทึกเมื่อเริ่มเล่นคลิป"""
        self._write("START", f"Unit: {unit} | EP: {episode} | URL: {url}")

    def log_end(self, unit, episode, url, duration, status="Success"):
        """บันทึกเมื่อเล่นคลิปจบ พร้อมสถานะ Success/Failed"""
        self._write("END", f"Unit: {unit} | EP: {episode} | เวลา: {duration} | สถานะ: {status} | URL: {url}")

    def log_info(self, message):
        """บันทึกข้อความทั่วไป"""
        self._write("INFO", message)

    def log_error(self, message):
        """บันทึกข้อผิดพลาด"""
        self._write("ERROR", message)
