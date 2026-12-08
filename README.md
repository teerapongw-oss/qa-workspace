# QA Workspace

Single-page tool for testers: pick a Jira **Project**, then the **Sprint(s)** or **Module(s)** (an Epic, a Version, a Component or a Label), review the Stories, and download one `.xlsx` test-case workbook. Later, when the BA changes Stories, **update that same file** instead of exporting a new one — what testers already wrote is not touched.

The workbook has a **Summary** sheet (status counts, Progress, Pass Rate), an **Index** sheet, and **one sheet per Story** named by its Jira key. Each Story sheet starts with a default row `TC_<KEY>_01`, a Test Result column tied to the Summary formulas, and a Test Coverage Matrix. A file made from Jira also has one *very hidden* sheet, `_qaws`, that remembers where it came from (Project, how it was pulled, the Story titles) so it can be updated later.

Each Story's sheet can be the standard one or **your team's own test-case sheet** (a *team template*, chosen per Project); Summary and Index are always the standard ones.

Two more jobs work on files the team already has, **without Jira**: **Add a Summary and Index to a team’s own file** (every team’s layout is different — the page adds a Test Result column where there is none, a Summary that counts it and an Index that links to each test-case sheet) and **Merge testers’ files into the standard template** (each tester wrote in a file of their own — you get one standard workbook).

The page has an **EN / TH** switch. The Excel output is always English.

## Get it and start it

```bash
git clone https://github.com/teerapongw-oss/qa-workspace.git
cd qa-workspace
python3 server.py        # Windows: py server.py
```

You need **Python 3.9+** (standard library only — nothing to install). The browser opens **http://127.0.0.1:8080** by itself. The terminal is only for starting the program: everything else is on the page.

**Next time, no terminal:** the first run puts a launcher next to `server.py` — **QA Workspace.command** on a Mac, **QA Workspace.bat** on Windows. Double-click it (you can drag it to the Dock or the desktop): it gets the latest version with `git pull` when it can, then starts the program. If the program is already running, starting it again just opens the page (it checks that the program on the port really is its own). `QAWS_NO_LAUNCHER=1` turns the launcher off.

Already cloned? `git pull` in the folder, start it again, and reload the page (Cmd+Shift+R / Ctrl+Shift+R).

### Sign in

The page opens on **Sign in to Jira** and asks for three things:

| Box | What to type |
|---|---|
| Jira site | `yourcompany.atlassian.net` — or paste any link from your Jira |
| Email | the email you sign in to Jira with |
| API token | create one at id.atlassian.com → Security → **API tokens** |

**Sign in and check access** then shows what your account may do before you start, and asks **What do you want to do?** — four choices: *Create a new file*, *Update a file you exported before*, *Add a Summary and Index to a team’s own file*, *Merge testers’ files into the standard template*. The same four stay at the top of the next page, so you can switch at any time. (A remembered sign-in asks too.) The check shows: ✓ the email and token are accepted (your name), ✓ the account is active, ✓ **Browse Projects** — how many Projects you can read Stories in, and a note that the program only reads Jira. If a check fails (no Project visible, deactivated account, Jira not answering) the page says what to ask your Jira admin, and the four choices are not offered. **No Jira access?** — continue without Jira and import a CSV or type the Stories in.

The token goes from the page to `server.py` once, on this computer only, and the box is emptied. It stays in the program's memory: never written to a file, never sent back to the page, never printed. Closing the program forgets it; **Sign out** forgets it at once. The page remembers the site and email (not the token) to fill the form next time.

**Remember on this computer:** tick it so you don't paste the token next time. On a **Mac** it goes to your macOS **login Keychain** (passed to `security` through standard input, never on a command line); on **Windows** it is encrypted with your Windows account (DPAPI) in `%APPDATA%\qa-workspace` — only you, on this computer, can decrypt it. Next time the page checks your access and goes straight in. **Sign out** removes it. If Jira stops accepting it (expired or revoked), the page forgets it and asks for a new one.

Optional: `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` in the environment sign in when the program starts (the access check still runs); `PORT` changes the port; `QAWS_NO_BROWSER=1` does not open the browser. If the port is busy (for example it is already running in another window), it starts on the next free port and opens that — it never opens a page served by another program.

Python from python.org on macOS starts without certificates (`CERTIFICATE_VERIFY_FAILED`); `server.py` then loads the system list (`/etc/ssl/cert.pem`) by itself. Certificates are always checked.

## Use it

1. Sign in (above), choose the **Project** (step 2).
2. **Pull by** (step 3): **Sprint**, or a Module kept in Jira as an **Epic**, a **Version** (Jira's Fix version, searched by its id), a **Component** or a **Label**. Each Project can use its own; the page remembers the choice per Project. Choose one or more, then **Pull User Stories**. Each Sprint / Module becomes one group. **Issue type** (below the list) is `Story` by default; type several separated by commas (`Story, Task, Bug`) or tick **All types** to pull every type except Epic and Sub-task (the page drops those from what Jira returns, so it does not depend on a Jira function).
3. **Review** (step 4): filter by **Epic / Module** and **Jira status** (several values each); when the list mixes issue types, each Jira ID shows its type underneath and an **Issue type** filter appears. Only rows that are shown *and* ticked go into the file.
4. **Story sheet** (step 5): **Standard**, or your team template (below). **Create .xlsx file**. The suggested name is `TCM_<Project>_<Sprints>_<year>.xlsx`. Upload it to SharePoint / OneDrive or Google Drive as a **new** file (Google Sheets opens it as it is).

### Team template (your own test-case sheet)

When a team writes test cases in its own layout, step 5 → **Add a team template…** → choose the team's `.xlsx`:

- Choose the **test-case sheet** (a sheet with `{{KEY}}` in it is picked first). The page finds the header row, the **test case ID** and **test result** columns, the **first test-case row**, and the last one when something like a sign-off block sits under the cases. Check them and **Save template**.
- Write placeholders where the Story should appear: `{{KEY}}`, `{{SUMMARY}}`, `{{EPIC}}`, `{{STATUS}}`, `{{GROUP}}` (Sprint / Module), `{{PROJECT}}`, `{{DATE}}`, `{{LINK}}` (the Story in Jira) — e.g. `TC_{{KEY}}_01` in the first case. Header / footer text works too.
- Each Story gets a copy of that sheet with the placeholders filled: formatting, merged cells, drop-down lists, conditional formats, formulas, pictures, notes, tables (renamed per sheet) and print titles are copied. Sheets the test-case sheet needs (a list for a drop-down) are kept; other sheets of the template are left out. Charts and other objects that cannot be copied per Story are listed before saving.
- **Summary counts the team's columns** (test case ID and test result, from the first to the last test-case row). It counts the standard results (Passed, PwC, Failed, Pending, Blocked, N/A, Deferred, Not Start, Skip); other values in the result column are flagged when you add the template.
- The template is saved **in this browser** and remembered per Project. **Download the standard sheet to start from** gives the standard Story sheet with the placeholders, ready to change.
- Updating a file made from a template works the same way: a new Story gets the team's sheet (a *very hidden* copy, `_qaws_tc`, is kept in the file for that); a changed title is written only in cells **above the test cases** that still hold the old title — a cell a tester reworded is left alone and reported.

### Update a file you exported before

Use this once testers have started writing, when the BA changed Stories or a Sprint / Module was added.

1. Download the team's file: SharePoint / OneDrive → ⋯ → **Download**; Google Sheets → File → Download → **Microsoft Excel (.xlsx)**.
2. At the top of the page choose **Update a file you exported before** and choose that file. The page picks its Project and Sprints / Modules and pulls them from Jira by itself. (A file made before this version does not say where it came from: choose the Project and Sprint / Module yourself once — after that it remembers.)
3. Step 4 marks every Story **New**, **Title changed**, **Moves to this Sprint** or **No change**, and starts filtered on what changed. Tick more Sprints / Modules in step 3 to add them to the same file.
4. **Update the file** (step 5). The browser's **Save** dialog opens with the team file's name, so you can replace your earlier download (no `name (1).xlsx`). Only these cells are written:
   - **Title changed** → the Story sheet's title bar reads `[Updated dd/mm/yyyy] new title` (team template: the title cells above the test cases); Summary and Index get the new title; the Summary **Remark** keeps the old title.
   - **New** → a new sheet each, in a new group at the end of Summary and Index (`Sprint 48 (added dd/mm)`, or the new Sprint's name). The Grand Total includes it.
   - **No longer in the Sprint / Module** → the sheet is kept; the Summary Remark says so (and the note goes away if the Story comes back).
   - **Carried over into a new Sprint** (Jira keeps every Sprint a Story was in) → **Moves to this Sprint**: the Story keeps its sheet, and its row moves from the old group to the new Sprint's group at the end of Summary and Index, with its Remark and its Index statuses — each Story is counted once, in its latest Sprint. A group left with no Story is removed and the Grand Total is made again. In step 4 its row in the old Sprint says *moves to “Sprint …”*; at the next update it says *in “Sprint …” in this file* (no duplicate error).
   - Nothing else — test cases, results, testers' own remarks, formatting — is changed. If nothing changed in Jira, no file is made.
5. Put it back **when nobody is editing it** (changes made in the meantime would be lost): SharePoint / OneDrive → ⋯ → **Check out**, upload into the same folder → **Replace**, **Check in** (version history keeps the old one); Google Sheets → File → Import → Upload → **Replace spreadsheet** (link and sharing stay the same).

**Old copy guard:** if you choose a copy that is older than one this computer already updated (an old download), the page says so in red and does not update it until you confirm it really is the latest. It knows only what this browser made or updated: for a file it has never seen, it says it cannot tell — download the latest copy from the team folder just before updating.

**Automatic check:** after you sign in, the page asks Jira about the files made or updated on this computer (a file checked in the last 10 minutes keeps that answer; **Check again now** any time) and names the Stories that changed, with an **Update this file** button that explains where to get the latest copy. **Stop checking** leaves a file out of this check (Undo is offered); an old copy of it is still recognised. Writing the change still needs the file — the page cannot write into SharePoint or Google Drive by itself.

## Add a Summary and Index to a team's own file

When a team's test cases are in its own layout and the file has no Summary, no Index or no result column: choose **Add a Summary and Index to a team's own file** (on the page that asks what to do, or at the top of the page) → choose the `.xlsx`. No Jira needed.

- The page finds the **test-case sheets** (a header row with a test case ID / No. / TC No. column in the first 60 rows) and, in each, the **result** column and the first and last test-case row. Sheets that are not test cases (cover, notes, lists) are shown unticked. You can untick a sheet or correct the columns.
- A sheet **with no result column gets a Test Result column inserted in front of its Remark column** (Remark / Remarks / Note / Comment / หมายเหตุ), with a drop-down of the 9 standard values and their colours; its heading looks like the Remark heading. Remark and the columns after it move one column to the right, like Excel's *Insert → Sheet Columns*: cells, widths, merges, formulas in every sheet that use them, named ranges, print area and titles, drop-downs, colour rules, links, the filter, comments and pictures follow. A sheet without a Remark column gets it after the table (looking like the table's last heading; a column with no heading but values is not written over). A sheet that already has a result column keeps it as it is. Columns are **not** moved when the sheet has an Excel table across Remark, a PivotTable, a chart on its data, sparklines, form controls or an array formula across Remark: the column goes after the table and the page says why. Nothing a tester wrote is lost.
- An **Index** sheet is added right after the Summary (named `Index`, or `QA Index` if the file already has one — the team's own is never touched), in the standard Index layout: one group named after the file, one row per **ticked test-case sheet** with the sheet name as a link, the Jira keys found in its name as the description, and the standard status columns. Sheets that are not test cases (cover, notes, lists, the team's own Summary) are not listed, and are not changed.
- A **Summary** sheet is added (named `Summary`, or `QA Summary` if the file already has one): one row per sheet with Total, Passed, PwC, Failed, Pending, Blocked, N/A, Deferred, Not Start, Skip, Progress and Pass Rate, counted by formulas over that sheet's own columns (`COUNTIFS`), so it follows what testers type.
- **Result words are matched for you** (Pass / OK / ผ่าน → Passed, Fail / NG / ไม่ผ่าน → Failed, …; an empty result counts as Not Start). Step 2 lists every word the file uses with what it counts as — change any of them; the choice is remembered in this browser.
- Run it again on the same file: the Summary and Index made last time are replaced (never a second copy), and a sheet the team added since is picked up. A file made by this page from Jira already has them: the page says so and points to **Update a file you exported before**. The original is never changed — you get a copy through the Save dialog or the download.

## Merge testers' files into the standard template

When each tester writes test cases in a file of their own: top of the page → **Merge testers' files into the standard template** → choose **all** the files (you can add more). The result is **one new workbook** in the standard layout: Summary, Index and one sheet per Story, every test case in the standard columns. Nothing is uploaded and the files you chose are not changed. No Jira needed.

- **Columns** are matched by heading (English and Thai: Description, Pre-condition, Test Step, Expected Result, Test Result, Tester, Priority, Defect, Remark, …). Anything in a column the standard layout has no place for is **kept in Remark** as `Heading: value`, so nothing a tester wrote is lost. Check or change the match per file before saving.
- **Story**: taken from the sheet name when it is a Jira key, else from a Story column, else from the sheet name. The same Story in several files becomes **one sheet** (the cases of every tester, in file order). Titles come from the source file when it has one; you can type them.
- **Test Result words** are matched as above (a word that is none of the 9 values is kept as typed and shown in amber in Summary). **Tester** is filled from the file name (editable) when a row has none. Files made by this page are read as they are, including their coverage matrix; the untouched first row (`TC_<KEY>_01`, Not Start, nothing else) is not copied.
- **The same test case no. twice in one Story** is kept and marked amber in the new file. Tick *Give every test case a new number* to renumber as `TC_<Story>_01, 02 …`; the old number is kept in Remark.
- Rows with text but no test case no. are not copied (the page counts them and says so). Text only: pictures, comments and colours stay in the source files.
- You choose the **group name** in Summary and Index (default `Merged test cases`) and the file name. Epic stays empty. The new file has no record of a Jira Project, so **Update a file you exported before** can use it only when you choose the Project and Sprint yourself, and only for sheets named by a Jira key.

## Without Jira access (just open the file)

Open `index.html` in a browser and use **Import CSV** or **Type it in**:

1. In Jira open your filter or search → **Export** → **Export CSV**.
2. The file needs the columns **Issue key** and **Summary**. Each Sprint becomes one group; Status and Epic / Parent summary are shown when present.
3. A file edited in Excel must be saved as **CSV UTF-8** first.

## What `server.py` does and does not do

- Listens on `127.0.0.1` only (this computer), never on the network.
- **Read-only towards Jira**: it only sends `GET`, for three things — who you are (sign-in and access check), Project list, issue search. It is not a general proxy; no write call exists. The only other calls are sign in / sign out on the program itself (`POST /api/login`, `/api/logout`, JSON only, 8 KB at most).
- Uses *your* Jira permissions (Project permissions and Issue Security apply). No service account, no other person's account. A 403 is shown as **Access Denied** with CSV / Type it in — nothing tries to get around it.
- Refuses requests whose `Host` / `Origin` is not itself, so other websites in your browser cannot use it or sign it in.
- Opens `127.0.0.1`, not `localhost` (which can resolve to `::1`, where another program could listen), and never opens a page on a port it did not start itself: an earlier run must prove it is this program with a secret only this user's runs know (`~/.qa-workspace`, readable by you only).
- Files it writes: the launcher next to `server.py`, and that secret. With **Remember on this computer**, the token goes to the macOS Keychain, or on Windows to a file encrypted with your Windows account — never to a file in clear.
- Not protected against other **user accounts on the same computer**: they can reach `127.0.0.1` too and could read Jira through a running server. Use it on your own computer.
- Talks only to the Jira site you gave (https, `*.atlassian.net` or `*.jira.com`), and never follows a redirect.

## Other rules the tool follows

- No tokens, passwords or secrets in the code, the page or the workbook.
- Jira / CSV / typed text is written as text cells, so a cell cannot run as a formula (formula injection).
- **Create** always makes a new workbook. **Update** reads the file you choose and gives back an updated copy through the browser's Save dialog or download; it never writes anywhere else.
- Team templates are kept in this browser only (IndexedDB), not sent anywhere.
- The browser keeps, for the automatic check, each file's name, Project, Sprints / Modules and Story titles — no test cases or results.
- Do not put Customer or Production data in screenshots, issues, or sample files you share from this repo.

## Verified and not verified

Verified (automated, Chromium via Playwright, Python 3.13), 33 suites, 1231 checks: the sign-in page and its Jira access check (no access, wrong token, try again, continue without Jira), UI flow at 1440 / 1280 / 390 px, EN/TH, CSV and manual input, bad input, accessibility, 300-story load, step 4 filters; sign-in on the page (wrong token, sign out, Origin / Host / size checks); pull by Sprint, Epic, Component and Label against a **mock** Jira; **update**: every cell a tester wrote is compared before / after (also when the team inserted columns, merged cells under the table, filled a formula down a column or used bold / colour in a Remark), on the file as the page made it, after openpyxl, after LibreOffice re-saves it, and after a real trip through **Google Sheets** (uploaded as a Google Sheet and downloaded by Google's own exporter); the updated file imported back into Google Sheets gives the right counts calculated by Google itself; 300 Stories + 20 new update in about 2 s. **Team templates**: a sheet with an image, a comment, a table, named ranges, print titles and a footer is copied for every Story (300 Stories in about 5 s), a sheet that already has test cases written is cleaned, and a team-template file survives a real Google Sheets round trip and is updated afterwards. **Add a Summary and Index to a team’s own file** is checked on synthetic team files (different header rows, Thai headings, no result column, merged cells, several test-case sheets, sheets that are not test cases, files made by this page): the added column, Summary and Index are recalculated in LibreOffice and equal an independent count (every Index link points at its sheet, also for names with an apostrophe), and every cell the team wrote is compared before / after. **The “What do you want to do?” page** is checked for what it shows, what each choice opens (and where the focus lands), remembered sign-in, Thai, keyboard, phone width, “Use another account” and “Continue without Jira”. **Merge testers’ files** is checked on synthetic tester files (the team’s own layouts, Thai headings, a Story column, standard files made by this page, duplicate numbers, renumbering, rows with no number, bad files, Thai UI, phone width, keyboard): the new workbook is recalculated in LibreOffice, read back with openpyxl and checked strictly, and every test case from every file is found in it. **Files from Google Drive and from SharePoint / Excel** (all four jobs): files exported by Google Sheets itself (uploaded as a Google Sheet and downloaded by Google's exporter; the Summary numbers in the files the page wrote were calculated by Google and equal LibreOffice's), and files made the way Excel saves them (shared strings with rich text, a calcChain, SharePoint's `docProps/custom.xml` and customXml, sensitivity label, tab selected on a later sheet, hidden rows, filters, tables with formulas, numeric IDs, results with stray spaces and capitals, the page's own file saved by Excel and run again) are read like the plain originals, every cell the team wrote is unchanged, and the strict package check finds nothing new. Result words that look like wildcards or operators (`* ? ~ <x =x`) count only themselves; a result text longer than 255 characters stays *Not counted*; sheets named `index` / `SUMMARY`, and 1,000 formatted empty rows, are handled. Files that are not a plain .xlsx (old .xls, .xlsm, .xlsb, encrypted, empty, CSV, Word, cut-off zip) get a clear message in every upload box. **Test Result in front of Remark** is checked on a synthetic file with everything that has to move (formulas in the same and in another sheet, formulas filled down and across the moved column, named range, print area and titles, filter, comment, picture, frozen panes, hidden column): every value LibreOffice calculates is the same before and after, at its moved place; sheets with an Excel table over Remark or a chart keep the column after the table and say why. **Carried-over Stories on Update** are checked end to end against a mock Jira (create from two Sprints → testers write → a new Sprint with carried-over and new Stories → update): the rows move to the new Sprint's group with their Remark and Index statuses, an emptied group goes, each Story is counted once, every number equals an independent count after LibreOffice recalculates, testers' work is untouched, and the next update has nothing to do. Remember on this computer is checked with stand-ins for the Mac Keychain and Windows DPAPI, and the launchers are checked as text. Workbook structure is checked strictly, and Summary numbers after LibreOffice recalculates equal an independent count.

**Final retest (every function), bugs found and fixed:** a sheet whose name has only non-ASCII letters (Thai, for example) was not renamed or recognised in formulas Excel writes without quotes; a damaged `qaws.files` entry in the browser storage broke the page; **Merge** copied the raw number Excel stores instead of what the tester sees (a date as 46347, 85% as 0.85, TC-007 as 7, TRUE as 1); Merge dropped the web address behind a link (now one address → the cell links there, several → each address is written after its text; links to a file on the tester’s computer or inside their workbook are not carried); a cell made of several long columns passed Excel’s 32,767-character limit (now cut with “…” and the page says so). Also checked and found sound: moving and deleting rows on team-decorated Summary / Index, the inserted Test Result column against about 2000 random formulas (recalculated in LibreOffice), running the Summary / Index job again on its own output, the local server’s checks, and a 300,000-row styled-blank sheet in Merge (about 11 s). Known limits: in a merged cell only the top-left cell holds the value, so Merge copies it to the first row only; a Story sheet renamed by the team shows “Sheet removed from file” on Update.

**Not verified:** the two file modes on a real team’s files, real Excel desktop / Excel for the web with a merged or summarised file (Google Sheets was tested for real; SharePoint could not be reached from the test machine, so Excel-saved files were made to look like Excel’s own and checked with LibreOffice and a strict package check; open the result once and compare the Summary with the Test Result column), a real Jira site with the new sign-in form and pull by Epic / Component / Label, Excel desktop / Excel for the web and SharePoint co-authoring with an updated file, Firefox, Safari, a real Windows PC (DPAPI, the .bat launcher) and the real macOS Keychain prompt. Update a copy first and compare the Summary with the Test Result column before relying on it.

---

## ภาษาไทย (สรุปสั้น)

- **เปิดใช้:** `git clone` (หรือ `git pull` ถ้ามีแล้ว) → `python3 server.py` เบราว์เซอร์จะเปิด http://127.0.0.1:8080 ให้เอง terminal ใช้แค่เปิดโปรแกรม
- **ครั้งต่อไปไม่ต้องใช้ terminal:** ดับเบิลคลิก **QA Workspace.command** (Mac) / **QA Workspace.bat** (Windows) ที่อยู่ข้าง server.py — ดึงเวอร์ชันล่าสุดแล้วเปิดโปรแกรมให้ ถ้าเปิดอยู่แล้วจะเปิดหน้าเว็บเดิม
- **หน้าล็อกอิน:** กรอก Jira site, อีเมล, API token → **ล็อกอินและตรวจสิทธิ์** แล้วหน้าเว็บถามว่า **วันนี้จะทำอะไร** (สร้างไฟล์ใหม่ / อัปเดตไฟล์ที่เคย export / เพิ่ม Summary และ Index ให้ไฟล์ของทีม / รวมไฟล์ของ tester) เลือกแล้วค่อยเข้าหน้าทำงาน ปุ่มสี่ตัวเดิมยังอยู่ด้านบนให้สลับได้ ก่อนหน้านั้นหน้าเว็บตรวจให้ว่า token ใช้ได้ บัญชียังใช้งานได้ และมีสิทธิ์ **Browse Projects** อ่าน Story ได้กี่ Project ถ้าไม่ผ่านจะบอกว่าต้องขออะไรจาก Jira admin (หรือทำต่อโดยไม่ใช้ Jira ด้วย CSV) token อยู่ในหน่วยความจำของโปรแกรมเท่านั้น — ติ๊ก **จำไว้ในเครื่องนี้** ได้ (Mac: เก็บใน Keychain · Windows: เข้ารหัสด้วยบัญชี Windows) กด **ออกจากระบบ** เพื่อลบ
- **ดึงตาม:** Sprint หรือ Module (Epic / Version / Component / Label) แต่ละ Project ใช้แบบของตัวเองได้ หน้าเว็บจำไว้ให้
- **Issue type:** ค่าเริ่มต้นคือ Story จะดึงหลาย type ให้คั่นด้วยจุลภาค (Story, Task, Bug) หรือติ๊ก **ทุก type** เพื่อดึงทุก type ยกเว้น Epic และ Sub-task ถ้ารายการมีหลาย type ขั้นที่ 4 จะแสดง type ใต้ Jira ID และมีตัวกรอง Issue type ให้ติ๊กเอาออกได้
- **template ของทีม:** ขั้นที่ 5 → **เพิ่ม template ของทีม…** → เลือกไฟล์ .xlsx ของทีม → เลือก sheet test case หน้าเว็บหาคอลัมน์ Test case ID / ผลทดสอบ / แถวแรก–แถวสุดท้ายให้ → **บันทึก template** ใส่ `{{KEY}}` `{{SUMMARY}}` `{{EPIC}}` `{{STATUS}}` `{{GROUP}}` `{{PROJECT}}` `{{DATE}}` `{{LINK}}` ตรงที่ต้องการ แต่ละ Story ได้สำเนา sheet ของทีม Summary / Index ยังเป็นแบบมาตรฐานแต่นับตามคอลัมน์ของทีม จำไว้ทีละ Project (เก็บในเบราว์เซอร์นี้)
- **อัปเดตไฟล์ที่เคย export:** ดาวน์โหลดไฟล์ของทีมเป็น .xlsx → เลือก **อัปเดตไฟล์ที่เคย export** ด้านบน → เลือกไฟล์ หน้าเว็บจะเลือก Project / Sprint และดึงจาก Jira ให้เอง → ขั้นที่ 4 แสดง **ใหม่ / ชื่อเปลี่ยน / ไม่เปลี่ยน** → กด **อัปเดตไฟล์**
  - กด **อัปเดตไฟล์** เบราว์เซอร์จะเปิดหน้าต่าง Save ด้วยชื่อไฟล์ของทีม (เขียนทับไฟล์ที่ดาวน์โหลดไว้ได้) ถ้าเลือกสำเนาเก่าที่เคยอัปเดตไปแล้ว หน้าเว็บจะเตือนสีแดงก่อน
  - ชื่อเปลี่ยน: หัว sheet ขึ้น `[Updated วันที่] ชื่อใหม่` (template ของทีม: เฉพาะช่องหัวเรื่องเหนือ test case ที่ยังเป็นชื่อเดิม) ชื่อเดิมเขียนใน Remark ของ Summary
  - Story ใหม่: เพิ่ม sheet ใหม่ และต่อท้าย Summary / Index เป็นกลุ่มใหม่
  - Story ที่ยกไป Sprint ใหม่ (ใน Jira อยู่หลาย Sprint): ขั้นที่ 4 ขึ้น **ย้ายมา Sprint นี้** sheet เดิมอยู่ที่เดิม แถวใน Summary / Index ย้ายจากกลุ่มเก่าไปกลุ่มของ Sprint ใหม่ พร้อม Remark และสถานะใน Index นับครั้งเดียว กลุ่มที่ไม่เหลือ Story ถูกลบ
  - Story หายจาก Sprint / Module: sheet ยังอยู่ เขียนหมายเหตุไว้
  - test case, ผลทดสอบ และ remark ของ tester ไม่ถูกแตะ ถ้า Jira ไม่เปลี่ยนจะไม่สร้างไฟล์
- **เพิ่ม Summary และ Index ให้ไฟล์ของทีม (ไม่ต้องใช้ Jira):** เลือก **เพิ่ม Summary และ Index ให้ไฟล์ของทีม** → เลือกไฟล์ .xlsx หน้าเว็บหา sheet ที่เป็น test case คอลัมน์ ID / ผลทดสอบ แถวแรก–แถวสุดท้ายให้ sheet ไหนไม่มีคอลัมน์ผล **จะแทรกคอลัมน์ Test Result ก่อนคอลัมน์ Remark ให้เอง** (drop-down 9 ค่า หน้าตาเหมือนหัว Remark; Remark และคอลัมน์ถัดไปเลื่อนไปทางขวา 1 คอลัมน์ สูตร / named range / print area / drop-down / สี / ลิงก์ / filter / comment / รูป เลื่อนตาม ถ้าไม่มี Remark จะเพิ่มท้ายตาราง ถ้า sheet มี Excel Table คร่อม Remark, Pivot, Chart, Sparkline, ปุ่ม/form control หรือสูตร array คร่อม Remark จะไม่เลื่อนคอลัมน์ แต่เพิ่มท้ายตารางและบอกเหตุผล) แล้วสร้าง sheet **Summary** (ถ้ามีชื่อนี้แล้วใช้ `QA Summary`) และ **Index** ต่อจากนั้น (ถ้ามีชื่อนี้แล้วใช้ `QA Index`) Index แบบมาตรฐาน: แถวละ 1 sheet ที่ติ๊กไว้ กดชื่อแล้วกระโดดไปที่ sheet นั้น ไม่ใส่ sheet ที่ไม่ใช่ test case (ปก, โน้ต, รายการ) และไม่แก้ sheet เหล่านั้น Summary แถวละ 1 sheet นับด้วยสูตร ผลที่ทีมพิมพ์เป็นคำอื่น (Pass, OK, ผ่าน …) จับคู่ให้อัตโนมัติ และแก้ได้ในขั้นที่ 2 ไฟล์เดิมไม่ถูกแก้ ได้สำเนาผ่านหน้าต่าง Save
- **รวมไฟล์ของ tester เข้า template มาตรฐาน (ไม่ต้องใช้ Jira):** เลือก **รวมไฟล์ของ tester เข้า template มาตรฐาน** ด้านบน → เลือกไฟล์ของทุกคน (เพิ่มทีหลังได้) → ได้ไฟล์ใหม่ 1 ไฟล์: Summary, Index และ 1 sheet ต่อ Story ทุก test case อยู่ในคอลัมน์มาตรฐาน คอลัมน์ที่มาตรฐานไม่มีที่ให้ ข้อความจะถูกเก็บไว้ใน Remark เป็น `หัวคอลัมน์: ค่า` ไม่หาย · Story เดียวกันจากหลายไฟล์รวมเป็น sheet เดียว · test case no. ซ้ำในสตอรี่เดียวกัน เก็บไว้ทั้งคู่และขึ้นสีเหลืองอำพัน (ติ๊กให้ทุกรายการได้เลขใหม่ได้) · ชื่อ Tester เติมจากชื่อไฟล์ · เก็บเฉพาะข้อความ (ลิงก์เว็บในเซลล์ติดไปด้วย: ถ้ามี 1 ลิงก์ในเซลล์ เซลล์นั้นกดไปที่ลิงก์ ถ้ามีหลายลิงก์ จะเขียน URL ต่อท้ายข้อความ · ลิงก์ไปไฟล์ในเครื่องหรือภายใน workbook ไม่ติดไป · เซลล์ที่ยาวเกิน 32,000 ตัวอักษรจะถูกตัดท้ายพร้อมแจ้งเตือน) ไม่มีรูป comment หรือสี · ไฟล์ใหม่ไม่มีข้อมูล Project ของ Jira ถ้าจะใช้ "อัปเดตไฟล์ที่เคย export" ต้องเลือก Project / Sprint เอง และได้เฉพาะ sheet ที่ตั้งชื่อเป็น Jira key
- **เอาไฟล์กลับ (ตอนไม่มีใครแก้ไฟล์อยู่):** SharePoint / OneDrive → ⋯ → **Check out** → อัปโหลดลงโฟลเดอร์เดิม → **Replace** → **Check in** / Google Sheets → File → Import → Upload → **Replace spreadsheet** (บอกทีมให้หยุดแก้สักครู่)
- **ตรวจอัตโนมัติ:** หลังล็อกอิน หน้าเว็บจะถาม Jira ให้ (ไฟล์ที่เพิ่งตรวจใน 10 นาทีใช้คำตอบเดิม) ว่าไฟล์ที่สร้างหรืออัปเดตจากเครื่องนี้มี Story ไหนเปลี่ยน แล้วขึ้นปุ่ม **อัปเดตไฟล์นี้** การเขียนลงไฟล์ยังต้องเลือกไฟล์เอง เพราะหน้าเว็บเขียนลง SharePoint / Google Drive เองไม่ได้
- **ตรวจแล้ว:** ไฟล์จาก Google Drive (export จาก Google Sheets จริง ตัวเลข Summary คำนวณโดย Google) และไฟล์ที่ทำให้เหมือนที่ Excel / SharePoint บันทึก ใช้ได้ทั้ง 4 โหมด ไฟล์ที่ไม่ใช่ .xlsx (.xls, .xlsm, .xlsb, ถูกเข้ารหัส, ว่าง, CSV, Word) ขึ้นข้อความอธิบายชัดเจน
- **ยังไม่ได้ตรวจ:** สองโหมดไฟล์ข้างบนกับไฟล์จริงของทีม และการเปิดไฟล์ที่รวม / เพิ่ม Summary ใน Excel จริง (SharePoint จริงเข้าไม่ได้จากเครื่องทดสอบ จึงทดสอบกับไฟล์จำลองสไตล์ Excel และ LibreOffice — เปิดดูสักครั้งแล้วเทียบ Summary กับคอลัมน์ผลก่อนใช้) · Jira จริงกับฟอร์มล็อกอินใหม่และการดึงตาม Epic / Component / Label, Excel desktop / Excel for the web และการแก้ไฟล์พร้อมกันใน SharePoint, Firefox, Safari, เครื่อง Windows จริง (DPAPI, ไฟล์ .bat) และหน้าต่างขออนุญาต Keychain จริงบน Mac — ลองอัปเดตสำเนาไฟล์ก่อน
