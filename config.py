# config.py
# ไฟล์ตั้งค่าต่าง ๆ ของโปรแกรม
# *** ฝัง Username / Password ไว้ที่นี่ ***
# ⚠️ คำเตือน: ใครเปิดไฟล์นี้ก็จะเห็นรหัสผ่าน ควรเก็บไฟล์ให้ปลอดภัย

# ===== ข้อมูลล็อกอิน (แก้ไขตรงนี้) =====
USERNAME = "u6911011662002"   # << ใส่ Username ของคุณตรงนี้
PASSWORD = "30102550"   # << ใส่ Password ของคุณตรงนี้

# ===== URL เริ่มต้น (หน้าบทเรียน) =====
# จะถูกเติมให้อัตโนมัติในช่อง URL ของโปรแกรม (แก้ไขได้)
DEFAULT_URL = "https://onlinecourse.dusit.ac.th/online/CEFR-A1-S69/review"

# ===== ตัวเลือก (Selector) สำหรับฟอร์มล็อกอิน =====
# โปรแกรมจะลองทีละตัวจนกว่าจะเจอ
LOGIN_USERNAME_SELECTORS = [
    "input[placeholder='Username']",
    "input[name='username']",
    "input[type='text']",
    "#username",
]
LOGIN_PASSWORD_SELECTORS = [
    "input[placeholder='Password']",
    "input[name='password']",
    "input[type='password']",
    "#password",
]
LOGIN_BUTTON_SELECTORS = [
    "button:has-text('Login')",
    "input[type='submit']",
    "button[type='submit']",
    "a:has-text('Login')",
]

# ===== ระยะเวลา (วินาที) =====
LOGIN_WAIT = 4           # รอหลังกดล็อกอินกี่วินาที
PAGE_LOAD_WAIT = 3       # รอหลังโหลดหน้าใหม่กี่วินาที
VIDEO_FIND_TIMEOUT = 30  # ค้นหาวิดีโอนานสุดกี่วินาที
