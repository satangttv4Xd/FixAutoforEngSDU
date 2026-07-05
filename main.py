# main.py
# ไฟล์หลักสำหรับเริ่มต้นโปรแกรม (Entry Point)
#
# วิธีรัน:           python main.py
# วิธี Build EXE:    pyinstaller --onefile --windowed main.py

import os

# บอก Playwright ให้หา browser ที่ path ที่ติดตั้งไว้จริง
# แก้ปัญหา PyInstaller bundle มองหา browser ใน temp folder ผิดที่
os.environ.setdefault(
    "PLAYWRIGHT_BROWSERS_PATH",
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "ms-playwright"),
)

from ui import main  # นำเข้าฟังก์ชัน main จากไฟล์ ui.py


if __name__ == "__main__":
    main()
