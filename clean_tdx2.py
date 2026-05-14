# -*- coding: utf-8 -*-
"""
Minimal cleanup:
  1. Delete ZTQRYXM.blk (stale old池3 data that conflicts with 池1's Chinese name)
  2. Delete blocknew.clr cache
  3. Check for any other old conflicting names
"""
import os, shutil

d = r'C:\new_tdx\T0002\blocknew'

# Files to delete (known stale/conflicting)
to_delete = [
    'ZTQRYXM.blk',       # old 池3 English name - has stale data AND its cfg name collides with 池1
]

# Check for old names that might still linger
old_names = ['ZTQRLYXMR.blk', '涨停前日量_阴线买入.blk', '涨停前日量阴线买入.blk']
for name in old_names:
    fp = os.path.join(d, name)
    if os.path.exists(fp):
        to_delete.append(name)
        print('Found old file: %s' % name)

# Delete stale files
for name in to_delete:
    fp = os.path.join(d, name)
    if os.path.exists(fp):
        os.remove(fp)
        print('DELETED: %s' % name)
    else:
        print('NOT FOUND: %s' % name)

# Clear cache
clr_path = os.path.join(d, 'blocknew.clr')
bak_path = clr_path + '.bak'
if os.path.exists(clr_path):
    shutil.copy2(clr_path, bak_path)
    print('\nBackup: blocknew.clr -> blocknew.clr.bak')
    os.remove(clr_path)
    print('DELETED: blocknew.clr (cache cleared)')

print('\nRemaining files:')
for f in sorted(os.listdir(d)):
    fp = os.path.join(d, f)
    print('  %-30s %d bytes' % (f, os.path.getsize(fp)))
