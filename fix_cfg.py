# -*- coding: utf-8 -*-
"""
Remove stale ZTQRYXM entry from blocknew.cfg.
The entry maps ZTQRYXM→"涨停量阴线买入" which conflicts with 池1's Chinese filename.
"""
import os, shutil

d = r'C:\new_tdx\T0002\blocknew'
cfg_path = os.path.join(d, 'blocknew.cfg')

# Read CFG
with open(cfg_path, 'rb') as f:
    data = f.read()

# Find the ZTQRYXM entry and its bounds
# Entry format: 10-byte ASCII name (null-padded) + GBK display name (null-terminated)
# We need to find the exact byte range

print('CFG size: %d bytes' % len(data))

# Strategy: build new cfg without ZTQRYXM entry
# Each entry: 10 bytes filename + GBK name + null terminator + padding?
# Let's find ZTQRYXM

idx = data.find(b'ZTQRYXM')
if idx == -1:
    print('ZTQRYXM not found in CFG, nothing to do')
else:
    print('ZTQRYXM found at offset %d' % idx)
    # The entry name is 7 bytes, padded to 10 with nulls
    entry_start = idx  # start of filename within the 10-byte slot

    # Find where this entry's data starts (the 10-byte aligned start)
    # Entries seem to be aligned, let's find the start of the 10-byte slot
    # If ZTQRYXM is at idx, the slot starts at idx (assuming 7 chars + 3 null padding)
    slot_start = idx
    slot_end = slot_start + 10  # 10-byte filename

    # After the 10-byte filename, find the null terminator of the display name
    display_start = slot_end
    null_pos = data.find(b'\x00', display_start)
    if null_pos > display_start:
        gbk_name = data[display_start:null_pos]
        try:
            display = gbk_name.decode('gbk')
            print('Entry name: 涨停量阴线买入' if display == '涨停量阴线买入' else 'Entry name: ' + display)
        except:
            print('Cannot decode GBK name at %d-%d' % (display_start, null_pos))
            print('Raw bytes: %s' % gbk_name.hex())

        # The entry ends at null_pos. But there might be padding after.
        # Let's look at the next entry by searching for the next ASCII filename pattern
        entry_end = null_pos + 1  # include null terminator

        # Remove this entry
        new_data = data[:slot_start] + data[entry_end:]
        print('Removed entry from offset %d to %d' % (slot_start, entry_end))
        print('New CFG size: %d bytes' % len(new_data))

        # Backup original
        bak_path = cfg_path + '.bak'
        shutil.copy2(cfg_path, bak_path)
        print('Backup saved: blocknew.cfg.bak')

        # Write new CFG
        with open(cfg_path, 'wb') as f:
            f.write(new_data)
        print('CFG updated')

# Verify
with open(cfg_path, 'rb') as f:
    data = f.read()
if b'ZTQRYXM' in data:
    print('\nWARNING: ZTQRYXM still in CFG after fix!')
else:
    print('\nOK: ZTQRYXM removed from CFG')
print('CFG now: %d bytes' % len(data))
