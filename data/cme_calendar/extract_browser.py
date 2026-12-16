"""Extract CME contract calendar (FND, last trade, last delivery) from browser pages."""
import re, json, sys
sys.path.insert(0, '.')
import neo_lib

PAGES = {'CL':182,'GC':183,'NG':184,'ZN':188}
DATE = re.compile(r'(\d{2} \w{3} \d{4})')

def split2(s):
    ms = DATE.findall(s)
    return (ms[0], ms[1]) if len(ms) >= 2 else (ms[0] if ms else s, '')

def parse(rows):
    out=[]
    for l in rows:
        parts=[p.strip() for p in l.strip('|').split('|')]
        if len(parts) < 8: continue
        month, code = parts[0], parts[1]
        first_trade, last_trade = split2(parts[2])
        settlement = parts[3]
        first_notice, last_notice = split2(parts[6])
        first_delivery, last_delivery = split2(parts[7])
        out.append(dict(contract_month=month, code=code, first_trade=first_trade,
                        last_trade=last_trade, settlement=settlement,
                        first_notice=first_notice, last_notice=last_notice,
                        first_delivery=first_delivery, last_delivery=last_delivery))
    return out

if __name__ == '__main__':
    n = neo_lib.N(); n.init()
    result={}
    for sym,pg in PAGES.items():
        t = neo_lib.text(n.call('read', {'page':pg}))
        i = t.find('Contract Month')
        rows=[l for l in t[i:].splitlines() if l.startswith('| ')][1:]  # skip separator
        result[sym]=parse(rows)
        print(sym, len(result[sym]), result[sym][0] if result[sym] else None)
    json.dump(result, open('cme_calendar_extracted.json','w'), indent=1)
    print('saved')
