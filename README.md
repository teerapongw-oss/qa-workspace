# QA Workspace

Single-page tool for testers: pick a Jira **Project → Sprint(s) → Stories**, review them, and download one `.xlsx` test-case workbook.

In the review step you can filter the list by **Epic / Module** and **Jira status**; each filter takes one or more values. Only the rows that are shown *and* ticked go into the file. Hidden rows keep their tick and come back when you press **Clear filters**; **Select all / Select none** act on the shown rows only.

The workbook has a **Summary** sheet (status counts, Progress, Pass Rate), an **Index** sheet, and **one sheet per Story** named by its Jira key. Each Story sheet starts with a default row `TC_<KEY>_01`, a Test Result column tied to the Summary formulas, and a Test Coverage Matrix.

The page has an **EN / TH** switch. The Excel output is always English.

## Get it

```bash
git clone https://github.com/teerapongw-oss/qa-workspace.git
cd qa-workspace
```

No build step and nothing to install. Two ways to use it:

### A. With Jira (local server)

You need **Python 3.9+** (standard library only) and your own **Jira Cloud API token**
(Atlassian account → Security → *Create and manage API tokens*). If your organization does not allow API tokens, use option B.

```bash
python3 server.py        # Windows: py server.py
```

It asks for your Jira site (`https://yourcompany.atlassian.net`), your email, and the API token (typing is hidden). Then open **http://localhost:8080** and press **Connect Jira**.
Optional: set `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` in the environment instead of typing them, and `PORT` to change the port.

If the page says *Could not connect to Jira* and Python reports `CERTIFICATE_VERIFY_FAILED` (common with the python.org installer on macOS), point Python at the macOS root certificates. Certificate checks stay on:

```bash
SSL_CERT_FILE=/etc/ssl/cert.pem python3 server.py
```

What `server.py` does and does not do:

- Listens on `127.0.0.1` only (this computer), never on the network.
- **Read-only**: it can only send `GET` to Jira, for three things — sign-in check, Project list, issue search. It is not a general proxy; no write call exists.
- Your token stays in the server's memory. It is not written to a file, not printed, not sent to the page.
- Uses *your* Jira permissions (Project permissions and Issue Security apply). No service account, no other person's account. If Jira answers 403 the page says **Access Denied** and points to CSV / Type it in — it does not try to get around it.
- Refuses requests whose `Host` / `Origin` is not itself, so other websites in your browser cannot use it.
- Talks only to the Jira site you typed, over https, and never follows a redirect.

### B. Without Jira access (just open the file)

Open `index.html` in a browser. Use **Import CSV** or **Type it in**:

1. In Jira open your filter or search → **Export** → **Export CSV**.
2. The file needs the columns **Issue key** and **Summary**. Each Sprint becomes one group; Status and Epic / Parent summary are shown when present.
3. A file edited in Excel must be saved as **CSV UTF-8** first.
4. In the page choose **Import CSV**, or use **Type it in** to paste keys and summaries.

The `.xlsx` is handed to your browser's normal download (check your Downloads folder).

## Other rules the tool follows

- No tokens, passwords or secrets in the code or in the page.
- Imported CSV / typed / Jira text is written as text cells so a cell cannot run as a formula (formula injection).
- It always creates a new workbook and never overwrites an existing one. If a file with the same name is already in a folder, keep both or rename — do not replace.
- Do not put Customer or Production data in screenshots, issues, or sample files you share from this repo.

## Verified and not verified

Verified (automated, Chromium via Playwright, Python 3.13): UI flow, EN/TH switch, CSV and manual input, bad input, 300-story load, step 4 multi-select filters (Epic / Module, Jira status: only shown and ticked rows reach the file); `server.py` against a **mock** Jira (reads, paging, 401 / 403 / 429, redirect not followed, read-only, Host / Origin checks, token never in a response); real browser download of the `.xlsx`. Workbook structure and formulas were checked with `openpyxl` and recalculated in LibreOffice.

One manual end-to-end run against a real Jira Cloud site (1 project, 1 Sprint, 10 stories, macOS + Chrome) created the workbook.

**Not verified:** Issue Security and rate limits on a real site, the filters on a real site, Excel desktop / Excel for the web with the Summary formulas, Firefox, Safari, Windows, Python versions other than 3.13. Try one small Sprint first and compare the Summary numbers with the Test Result column before relying on it.

---

## ภาษาไทย (สรุปสั้น)

เครื่องมือหน้าเว็บสำหรับ Tester: เลือก Jira Project → Sprint → Story แล้วดาวน์โหลด workbook `.xlsx` สำหรับ test case (Summary + Index + 1 sheet ต่อ Story ตั้งชื่อตาม Jira key)

- **มี Jira (ใช้ API token ของตัวเอง):** `git clone` แล้วรัน `python3 server.py` ใส่ site / อีเมล / API token (พิมพ์แล้วไม่แสดง) จากนั้นเปิด http://localhost:8080 กด **เชื่อมต่อ Jira** server ฟังเฉพาะเครื่องนี้ ส่ง GET อย่างเดียว ไม่เขียนอะไรลง Jira และ token ไม่เข้าไปในหน้าเว็บ
- **ไม่มีสิทธิ์ / ไม่อยากใช้ token:** เปิด `index.html` ตรงๆ แล้วใช้ **Import CSV** (Jira → Export CSV ต้องมี `Issue key` กับ `Summary`) หรือ **Type it in**
- ขั้นตรวจทาน Story กรองได้ตาม **Epic / Module** และ **Jira status** (เลือกได้หลายค่า) ไฟล์จะมีเฉพาะแถวที่แสดงอยู่และติ๊กไว้ แถวที่ซ่อนยังจำการติ๊กไว้ กด **ล้างตัวกรอง** แล้วจะกลับมา
- ถ้าเชื่อมต่อ Jira ไม่ได้และ Python ขึ้น `CERTIFICATE_VERIFY_FAILED` (เจอบ่อยกับ Python จาก python.org บน Mac) ให้รัน `SSL_CERT_FILE=/etc/ssl/cert.pem python3 server.py`
- ไฟล์ที่ได้เป็นภาษาอังกฤษเสมอ ดาวน์โหลดผ่านเบราว์เซอร์ และสร้างไฟล์ใหม่ทุกครั้ง ไม่เขียนทับของเดิม
- **ยังไม่ได้ตรวจ:** Issue Security / rate limit และตัวกรองกับ Jira จริง, Excel desktop / Excel for the web, Firefox, Safari, Windows (Jira Cloud จริงลองครบทั้งสายแล้ว 1 รอบ: 1 Project, 1 Sprint, 10 Story บน Mac + Chrome)
