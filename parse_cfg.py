# -*- coding: utf-8 -*-
import os, struct

d = r'C:\new_tdx\T0002\blocknew'
with open(os.path.join(d, 'blocknew.cfg'), 'rb') as f:
    data = f.read()
print('Total CFG size: %d bytes\n' % len(data))

# Find entries by looking for known patterns
# The structure seems to be: entries with display names, separated by null padding
# Each entry: [10 bytes filename + nulls] + [GBK display name bytes + 00]

# Let's scan for patterns: lowercase ASCII + digits, 2-10 chars, followed by null padding
# and then GBK bytes

i = 0
entries = []
while i < len(data) - 10:
    # Look for a non-null sequence that looks like ASCII filename
    if data[i] == 0:
        i += 1
        continue

    # Read up to 10 bytes as potential filename
    chunk = data[i:i+10]
    # Remove trailing nulls
    fname = chunk.rstrip(b'\x00').decode('ascii', errors='replace')

    if len(fname) >= 2 and all(c.isascii() and (c.isalnum() or c in '.-_') for c in fname):
        # Found potential filename entry
        name_end = i + 10  # end of 10-byte slot

        # After the 10-byte slot, data is the display name (GBK, null-terminated)
        rest = data[name_end:]
        null_pos = rest.find(b'\x00')

        if null_pos > 0:
            gbk_data = rest[:null_pos]
            try:
                display = gbk_data.decode('gbk')
                entry_len = 10 + null_pos + 1  # 10 bytes name + gbk bytes + null
                entries.append((i, fname, display, entry_len))
                print('ENTRY: offset=%-4d  [%s] (%d bytes) -> "%s"  entry_bytes=%d'
                      % (i, fname.ljust(10), len(fname), display, entry_len))
            except:
                pass
        i += 1
    else:
        i += 1

print('\nTotal entries: %d' % len(entries))

# Find ZTQRYXM specifically
for offset, fname, display, entry_len in entries:
    if fname == 'ZTQRYXM':
        print('\nZTQRYXM entry found:')
        print('  Offset: %d' % offset)
        print('  Display: %s' % display)
        print('  Entry bytes: %d (offset %d to %d)' % (entry_len, offset, offset + entry_len))
        print('  Raw hex around entry:')
        start = max(0, offset - 5)
        end = min(len(data), offset + entry_len + 5)
        print('     %s' % data[start:end].hex())
        break
else:
    print('\nZTQRYXM not found in entries (but b\'ZTQRYXM\' in data = %s)' % (b'ZTQRYXM' in data))
