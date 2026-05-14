# -*- coding: utf-8 -*-
"""
Clean up stale/conflicting .blk files and clear TDX cache
"""
import os

d = r'C:\new_tdx\T0002\blocknew'

# Files to KEEP (池1, 池2, 池3 current files)
keep = {
    '涨停量阴线买入.blk',    # 池1 中文
    'ZTLYXMR.blk',          # 池1 英文
    '涨停量阳K线买入.blk',   # 池2 中文
    'ZTLYKXMR.blk',          # 池2 英文
    '涨停前日量阴买入.blk',   # 池3 中文 (新名字)
    'ZTC3.blk',              # 池3 英文
    '今日精选.blk',          # daily
    'JRJX.blk',             # daily
    '三池扫描.blk',          # 三池扫描
    'blocknew.cfg',
    'zxg.blk',              # 自选股
    'zxgmore.dat',          # 自选股数据
}

# Backup blocknew.clr first
clr_path = os.path.join(d, 'blocknew.clr')
bak_path = clr_path + '.bak'
if os.path.exists(clr_path) and not os.path.exists(bak_path):
    import shutil
    shutil.copy2(clr_path, bak_path)
    print('Backup: blocknew.clr -> blocknew.clr.bak')

# Delete stale/conflicting files
for f in sorted(os.listdir(d)):
    if f in keep:
        print('KEEP: %s' % f)
        continue
    fp = os.path.join(d, f)
    if os.path.isfile(fp):
        os.remove(fp)
        print('DELETE: %s' % f)
    else:
        print('SKIP (dir): %s' % f)

# Delete blocknew.clr cache
if os.path.exists(clr_path):
    os.remove(clr_path)
    print('\nDeleted blocknew.clr (TDX will rebuild on restart)')

print('\nDone. Files remaining:')
for f in sorted(os.listdir(d)):
    fp = os.path.join(d, f)
    print('  %s (%d bytes)' % (f, os.path.getsize(fp)))
