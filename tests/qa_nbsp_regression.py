#!/usr/bin/env python3
"""Run with Python + Playwright + openpyxl, Chromium installed. Synthetic data only."""
import sys, tempfile, threading
from pathlib import Path
from openpyxl import Workbook, load_workbook
from playwright.sync_api import sync_playwright
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server

def main():
    srv = server.make_server(None, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory() as d, sync_playwright() as p:
            d = Path(d); f = d/'input.xlsx'; w = Workbook(); s = w.active; s.title='Confirm_AB-123'
            s.append(['Test Case ID', 'Description', 'Test Result']); s.append(['\u00a0','', 'Passed'])
            for i in range(1, 122): s.append([f'TC_{i:03}', 'Synthetic scenario', 'Passed'])
            w.save(f); browser = p.chromium.launch(); pg=browser.new_page(); pg.goto(f'http://127.0.0.1:{srv.server_address[1]}/')
            pg.wait_for_selector('#lgSite:visible'); pg.click('#btnNoJira'); pg.check('#jobSum'); pg.set_input_files('#sumFile', str(f)); pg.wait_for_selector('#sumTbl')
            assert pg.evaluate('S.sumFile.info.sheets.find(x => x.name === "Confirm_AB-123").cases') == 121
            formula=pg.evaluate('countTestIds("A2:A1048576")'); assert '"<>\u00a0"' in formula and 'CHAR(' not in formula
            pg.evaluate('''() => { window.__saved = null; window.showSaveFilePicker = async o => ({name:o.suggestedName, createWritable:async()=>({write:async b=>{window.__saved=Array.from(b)}, close:async()=>{}})}); }''')
            pg.click('#btnSum'); pg.wait_for_selector('#sumMsg .msg.ok'); out=d/'output.xlsx'; out.write_bytes(bytes(pg.evaluate('window.__saved')))
            c=load_workbook(out, data_only=True)['Summary']; z=load_workbook(out)['Summary']; r=next(r for r in range(1,c.max_row+1) if c.cell(r,1).value=='Confirm_AB-123')
            assert c.cell(r,13).value == c.cell(r,14).value == 121
            assert '\u00a0' in z.cell(r,13).value and '\u00a0' in z.cell(r,14).value
            browser.close(); print('PASS: 121 real IDs; NBSP row excluded from preview, Total and Passed; literal Unicode in saved formulas')
    finally:
        srv.shutdown(); srv.server_close()
if __name__=='__main__': main()
