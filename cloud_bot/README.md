# J.A.R.V.I.S. Cloud All-in-One — คู่มือขึ้น Oracle Cloud 24/7 (`S̷A̷N̷I̷O̷R`)

บอท **`J.A.R.V.I.S.` ตัวเดียวควบทุกตำแหน่ง 24 ชั่วโมง** สำหรับรันบน **Oracle Cloud Free Tier (Always Free)** กิน RAM เพียง ~50 MB:
- **👑 โซนส่วนตัวของ Founder:** คุยกับ J.A.R.V.I.S. (บุคลิกท่าน/เจ้านาย), แตก Thread ซักค้านไอเดียใน `🔮│pensieve-grill`, รันโค้ด Python Sandbox ใน `⚗️│room-of-sandbox`, `/status`, `/brief`, `/announce` (Daily Prophet), `/sandbox`, `/clear` & `!clear`
- **🛡️ โซนเพื่อน Common Room:** Auto-Role `🛡️ เพื่อนซี้` + จดหมายต้อนรับชานชาลา 9¾, คุยเล่น (`จราวิส`/`jarvis`/@mention แยกท่อปลอดภัย + Cooldown 20 วิ), `/party`, `/pick`, `/poll`, `/sort` (หมวกคัดสรร 4 บ้าน), `/trivia` (24 ข้อ), `/leaderboard`

## ขั้นตอนขึ้น Oracle Cloud (5 ขั้นจบ)

### 1. สมัคร Oracle Cloud Free Tier
- สมัครที่ `cloud.oracle.com` เลือก **Home Region = Singapore**

### 2. สร้างเครื่อง Ubuntu ฟรี
- เมนู **Compute → Instances → Create Instance**
- **Image:** Ubuntu 22.04 หรือ 24.04
- **Shape:** AMD `VM.Standard.E2.1.Micro` *(Always Free Eligible)*
- กด **Save Private Key** เก็บไฟล์ `.key` ไว้ในเครื่องท่าน แล้วกด **Create**

### 3. ส่งโฟลเดอร์ `C:\JARVIS\cloud_bot\` ขึ้นเครื่อง Oracle (รันใน PowerShell บนคอมท่าน)
```powershell
scp -i C:\path\to\oracle.key -r C:\JARVIS\cloud_bot ubuntu@<PUBLIC_IP>:~/
```

### 4. SSH เข้าเครื่อง Ubuntu แล้วตั้งค่า + สั่งรัน 24 ชม.
```bash
ssh -i C:\path\to\oracle.key ubuntu@<PUBLIC_IP>
cd ~/cloud_bot
cp .env.example .env
nano .env
# ใส่ DISCORD_TOKEN (ของ J.A.R.V.I.S.), DISCORD_OWNER_USER_ID, GROQ_API_KEY และ GEMINI_API_KEY
chmod +x install_oracle_ubuntu.sh
./install_oracle_ubuntu.sh
```
ตรวจสถานะการทำงาน:
```bash
sudo systemctl status jarvis-cloud-bot
sudo journalctl -u jarvis-cloud-bot -f
```

### 5. ปิด Discord Gateway ในคอมบ้าน (กันตอบเบิ้ล 2 รอบ)
เพิ่ม 1 บรรทัดใน `C:\JARVIS\.env` บนคอมที่บ้าน:
```env
DISCORD_ENABLE_GATEWAY=false
```
*(ท่านยังเปิด `jarvis.py` ใช้งานหน้าจอ HUD / เสียง / MCP ในคอมที่บ้านได้ตามปกติ โดยไม่ชนกับบอทบน Oracle Cloud ครับ)*
