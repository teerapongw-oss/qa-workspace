# QA Workspace

Single-file web tool for testers: pick a Jira **Project → Sprint(s) → Stories**, review them, and download one `.xlsx` test-case workbook.

The workbook has a **Summary** sheet (status counts, Progress, Pass Rate), an **Index** sheet, and **one sheet per Story** named by its Jira key. Each Story sheet starts with a default row `TC_<KEY>_01`, a Test Result column tied to the Summary formulas, and a Test Coverage Matrix.

The page has an **EN / TH** switch. The Excel output is always English.

## Run it locally

```bash
git clone https://github.com/teerapongw-oss/qa-workspace.git
cd qa-workspace
open index.html            # macOS  (Windows: start index.html)
# or serve it:
python3 -m http.server 8080   # then open http://localhost:8080
```

No build step, no dependencies, no server code. Everything runs in your browser and nothing is uploaded.

## What works where

| Where you open it | Pull from Jira | Import CSV | Type it in | Download .xlsx |
|---|---|---|---|---|
| Locally (`index.html`) | No | Yes | Yes | Yes |
| As a Claude artifact | Yes | Yes | Yes | Yes |

**Pull from Jira only works inside Claude.** It calls your own Atlassian connector through the Claude artifact runtime (`window.claude`), so it uses *your* Jira permissions. Opened locally there is no connector, so the page shows the CSV and Type-it-in routes instead.

To get stories in locally:

1. In Jira open your filter or search → **Export** → **Export CSV**.
2. The file needs the columns **Issue key** and **Summary**. Each Sprint becomes one group; Status and Epic / Parent summary are shown when present.
3. A file edited in Excel must be saved as **CSV UTF-8** first.
4. In the page choose **Import CSV**, or use **Type it in** to paste keys and summaries by hand.

## Security rules the tool follows

- No tokens, passwords, API keys or secrets anywhere in the code, and no network calls of its own.
- Jira access only through the viewer's own connector permissions (Project permissions and Issue Security apply). No service account, no other person's account. If access is denied, the page says so and points to CSV import or Type-it-in.
- Imported CSV / typed text is sanitized so a cell cannot start a formula (formula injection).
- It always creates a new workbook and never overwrites an existing one.
- Do not put Customer or Production data in screenshots, issues, or sample files you share from this repo.

## Verified and not verified

Verified with automated checks in Chromium (Playwright): UI flow, EN/TH switch, CSV and manual fallback, bad input, 300-story load, keyboard / contrast checks. Workbook structure and formulas were checked with `openpyxl` and recalculated in LibreOffice.

**Not verified:** a real Jira site (paging, Issue Security, real error texts), Excel desktop / Excel for the web with the Summary formulas, Firefox, Safari. Try a small Sprint first and compare the Summary numbers with the Test Result column before relying on it.

---

## ภาษาไทย (สรุปสั้น)

เครื่องมือหน้าเว็บไฟล์เดียวสำหรับ Tester: เลือก Jira Project → Sprint → Story แล้วดาวน์โหลด workbook `.xlsx` สำหรับ test case (Summary + Index + 1 sheet ต่อ Story ตั้งชื่อตาม Jira key)

- **รันบนเครื่อง:** `git clone` แล้วเปิด `index.html` ได้เลย ไม่ต้องติดตั้งอะไร
- **ดึง Jira ได้เฉพาะเมื่อเปิดเป็น Claude artifact** (ใช้สิทธิ์ Jira ของคนที่เปิดเอง) เปิดบนเครื่อง Local จะดึง Jira ไม่ได้ ให้ใช้ **Import CSV** (Jira → Export CSV มีคอลัมน์ `Issue key` และ `Summary`) หรือ **Type it in**
- ไฟล์ที่ได้เป็นภาษาอังกฤษเสมอ และจะสร้างไฟล์ใหม่ทุกครั้ง ไม่เขียนทับของเดิม
- **ยังไม่ได้ตรวจ:** Jira จริง, Excel desktop / Excel for the web, Firefox, Safari
