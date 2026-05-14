# -*- coding: utf-8 -*-
import json, os
pool3 = json.load(open(r'C:\Users\Administrator\pool_yang3.json', encoding='utf-8'))
BLOCKNEW = r'C:\new_tdx\T0002\blocknew'
lines = [f"{'1' if s['prefix']=='sh' else '0'}{s['code']}" for s in pool3]
content = ('\r\n' + '\r\n'.join(lines)).encode('gbk')
for fn in ['ZTLYKXMR.blk', 'ZTLYKXM.blk']:
    with open(os.path.join(BLOCKNEW, fn), 'wb') as f:
        f.write(content)
    print(f'{fn}: {len(lines)}只')
clr = os.path.join(BLOCKNEW, 'blocknew.clr')
if os.path.exists(clr): os.remove(clr)
print('完成')
