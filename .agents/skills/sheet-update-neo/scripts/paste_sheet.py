#!/usr/bin/env python3
"""Paste TSV into Google Sheets via neo MCP evaluate_in_page.
Usage: paste_sheet.py <page> <tsv_path> <start_cell>   e.g. paste_sheet.py 302 payload.tsv B1

Selects <start_cell> via the Name Box (#t-name-box), then dispatches a
ClipboardEvent paste with text/plain TSV. Empty lines in the TSV paste as
blank rows (alignment preserved). ALWAYS verify by CSV/gviz read-back
afterwards — dispatched:false has still landed successfully (2026-12-15).
Tested 2026-12-15 (mimo seat). Requires neo.py in the same directory.
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from neo import init, call, text_of

page = int(sys.argv[1])
tsv_path = sys.argv[2]
start = sys.argv[3]  # e.g. B1, A119, M2

with open(tsv_path) as f:
    tsv = f.read().rstrip("\n")

js = f"""
const TSV = {json.dumps(tsv)};
const nb = document.querySelector('#t-name-box');
if (!nb) throw new Error('name box not found');
nb.focus();
nb.value = {json.dumps(start)};
for (const type of ['input','keydown','keypress','keyup']) {{
  const ev = type.startsWith('key')
    ? new KeyboardEvent(type, {{key:'Enter', code:'Enter', keyCode:13, which:13, bubbles:true, cancelable:true}})
    : new Event(type, {{bubbles:true, cancelable:true}});
  nb.dispatchEvent(ev);
}}
await new Promise(r => setTimeout(r, 600));
const target = document.activeElement && document.activeElement.classList.contains('cell-input')
  ? document.activeElement : document;
const dt = new DataTransfer();
dt.setData('text/plain', TSV);
const pasteEv = new ClipboardEvent('paste', {{clipboardData: dt, bubbles:true, cancelable:true}});
const ok = target.dispatchEvent(pasteEv);
return JSON.stringify({{target: target.tagName + '.' + (target.className||'').slice(0,30), dispatched: ok, activeAfter: (document.activeElement.tagName||'') + '.' + (document.activeElement.className||'').slice(0,40), nameBox: nb.value}});
"""

init()
res = call("evaluate_in_page", {"page": page, "code": js}, timeout=90)
print(text_of(res)[:1500])
