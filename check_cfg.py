# -*- coding: utf-8 -*-
with open(r'C:\new_tdx\T0002\blocknew\blocknew.cfg', 'rb') as f:
    data = f.read()
print('CFG file: %d bytes\n' % len(data))

# Parse entries: 10-byte ASCII filename + GBK null-terminated display name
i = 0
while i < len(data) - 10:
    # Skip null bytes
    if data[i] == 0:
        i += 1
        continue
    fname = data[i:i+10].rstrip(b'\x00').decode('ascii', errors='replace')
    if fname and all(c.isascii() and (c.isalnum() or c in '.-_') for c in fname):
        rest = data[i+10:]
        null_pos = rest.find(b'\x00')
        if null_pos > 0:
            try:
                display = rest[:null_pos].decode('gbk')
                print('  [%s] -> "%s"' % (fname.ljust(10), display))
            except:
                pass
    i += 1
