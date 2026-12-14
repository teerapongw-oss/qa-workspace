#!/usr/bin/env python3
"""Offline UI regression for NBSP-only IDs and live Excel Summary formulas.
Uses synthetic workbooks only; no Jira or localhost browser access required.
"""
import os
import shutil
import tempfile
from pathlib import Path

from openpyxl import Workbook, load_workbook
from playwright.sync_api import sync_playwright
from qa_summary_auto_regression import recalc, read_rows

ROOT = Path(__file__).resolve().parents[1]
SHEET = 'Confirm_AB-123'


def main():
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        d = Path(tmp)
        source = d / 'input.xlsx'
        w = Workbook()
        s = w.active
        s.title = SHEET
        s.append(['Test Case ID', 'Description', 'Test Result'])
        s.append(['\u00a0', 'Not a test case', 'Passed'])
        s.append([' \u00a0 ', 'Not a test case', 'Passed'])
        for i in range(1, 122):
            s.append([f'TC_{i:03}', 'Synthetic scenario', 'Passed'])
        w.save(source)
        w.close()
        exe = os.environ.get('CHROMIUM_PATH') or shutil.which('chromium')
        browser = p.chromium.launch(**({'executable_path': exe, 'args': ['--no-sandbox']} if exe else {}))
        try:
            pg = browser.new_page(accept_downloads=True)
            errors = []
            pg.on('pageerror', lambda e: errors.append(str(e)))
            pg.evaluate('''()=>{const m=new Map();Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}})}''')
            pg.set_content((ROOT/'index.html').read_text(), wait_until='domcontentloaded')
            pg.wait_for_selector('#q2HomeTitle')
            pg.locator('.q2-task[data-job=sum]').click()
            pg.locator('#sumFile').set_input_files(str(source))
            pg.wait_for_selector('#btnSum')
            assert pg.evaluate('S.sumFile.info.sheets.find(x=>x.name==="Confirm_AB-123").cases') == 121
            assert pg.evaluate('sumPlan().sheets.find(x=>x.name==="Confirm_AB-123").cv.total') == 121
            print('PASS: actual Summary UI import and preview exclude both NBSP-only ID rows', flush=True)
            pg.evaluate('''()=>{S.dl=null;window.showSaveFilePicker=undefined}''')
            with pg.expect_download(timeout=15000) as event:
                pg.locator('#btnSum').click()
            out = d/'output.xlsx'
            event.value.save_as(str(out))
            pg.wait_for_selector('#sumMsg .msg.ok')
            cached = read_rows(out, 'Summary')[SHEET]
            assert cached['total'] == cached['Passed'] == 121, cached
            formulas = load_workbook(out)
            try:
                r = next(row for row in formulas['Summary'].iter_rows() if row[0].value == SHEET)
                assert r[12].data_type == r[13].data_type == 'f'
                assert formulas[SHEET]['A2'].value == '\u00a0'
                assert formulas[SHEET]['A3'].value == ' \u00a0 '
                # Strip cached formula results, then independently recalculate.
                formulas.calculation.calcMode = 'auto'
                formulas.calculation.fullCalcOnLoad = True
                uncached = d/'uncached.xlsx'
                formulas.save(uncached)
            finally:
                formulas.close()
            recalculated = recalc(uncached, d)
            assert recalculated is not None, 'LibreOffice is required for the NBSP formula regression'
            live = read_rows(recalculated, 'Summary')[SHEET]
            assert live['total'] == live['Passed'] == 121, live
            assert not errors, errors
            print('PASS: downloaded XLSX preserves NBSP rows; cached and independently recalculated Total/Passed = 121', flush=True)
        finally:
            browser.close()


if __name__ == '__main__':
    main()
