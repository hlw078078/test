# -*- coding: utf-8 -*-
import os

d = r'C:\new_tdx\T0002\blocknew'

# Check ZTQRYXM.blk vs ZTC3.blk
with open(os.path.join(d, 'ZTQRYXM.blk'), 'rb') as f:
    ztqryx = f.read()
with open(os.path.join(d, 'ZTC3.blk'), 'rb') as f:
    ztc3 = f.read()

print('ZTQRYXM.blk: %d bytes' % len(ztqryx))
print('  Lines: %d' % len(ztqryx.split(b'\r\n')))

print('ZTC3.blk: %d bytes' % len(ztc3))
print('  Lines: %d' % len(ztc3.split(b'\r\n')))

# Check if they have same content (without trailing CRLF)
ztqryx_clean = ztqryx.rstrip(b'\r\n')
ztc3_clean = ztc3.rstrip(b'\r\n')
print('\nSame content (ignoring trailing CRLF):', ztqryx_clean == ztc3_clean)

# Now check blocknew.clr
clr_path = os.path.join(d, 'blocknew.clr')
with open(clr_path, 'rb') as f:
    clr = f.read()
print('\nblocknew.clr: %d bytes' % len(clr))
# Save a backup
backup = clr_path + '.bak'
if not os.path.exists(backup):
    with open(backup, 'wb') as f:
        f.write(clr)
    print('  Backup saved to: blocknew.clr.bak')
