# -*- coding: utf-8 -*-
import struct

with open(r'C:\new_tdx\T0002\blocknew\blocknew.cfg', 'rb') as f:
    data = f.read()
print('CFG file: %d bytes\n' % len(data))
print('Hex dump:')
print(data.hex())
print()

# Try to understand the structure: seems like each entry has 10 bytes filename
# followed by GBK display name (null-terminated)
i = 0
entries = []
while i < len(data) - 10:
    if data[i] == 0:
        i += 1
        continue

    # Check if bytes at i look like ASCII filename (10 bytes max)
    fname_bytes = data[i:i+10]
    # Check if this is a plausible filename (ASCII alphanumeric + . - _)
    fname_str = fname_bytes.rstrip(b'\x00').decode('ascii', errors='replace')

    if fname_str and all(c.isascii() and (c.isalnum() or c in '.-_') for c in fname_str) and len(fname_str) >= 2:
        # After filename, look for GBK or ASCII text until null
        rest = data[i+10:]
        null_pos = rest.find(b'\x00')
        if null_pos > 0:
            display_raw = rest[:null_pos]
            try:
                display = display_raw.decode('gbk')
                entries.append((fname_str, display, i))
                print('  [%s] (%d bytes) -> "%s"  (%d)' % (fname_str.ljust(10), len(fname_str), display, i))
            except:
                try:
                    display = display_raw.decode('utf-8', errors='replace')
                    print('  [%s] (%d bytes) -> (UTF8?) "%s"  (%d)' % (fname_str.ljust(10), len(fname_str), display, i))
                except:
                    print('  [%s] -> (cannot decode: %s)' % (fname_str.ljust(10), display_raw.hex()))
    i += 1
