# MIPS firmware space checks

Use check-mips-image.py on the build host for a FreshTomato-to-FreshTomato
upgrade using the NOR mtd-write path. Use image-size.py separately for file
size comparisons. Neither tool validates an image for installation.

## Measure once per device and layout

On the target, run `cat /proc/mtd`. Save the output on the build host, for
example as `E3000.mtd`. Keep it outside Git and refresh it after any layout
change. Verify the device and hardware revision yourself. A partition dump
does not identify the model.

```sh
python3 tools/ci/check-mips-image.py --model E3000 --mtd E3000.mtd big-vpn.trx bt.trx
python3 tools/ci/check-mips-image.py --model E3000 --mtd E3000.mtd --min-free 16384 big-vpn.trx
python3 tools/ci/check-mips-image.py --model E4200v1 --estimate candidate.bin
python3 tools/ci/tests/test_mips_image.py
```

Supply only images intended for the selected model. Use unpacked files.
Select one source of geometry explicitly. An invalid dump never falls
back to an estimate. Use --estimate only for preliminary comparisons.

## Catalogue and assumptions

| Model selector | Linksys code | Nominal flash | Estimated linux bytes |
| --- | --- | ---: | ---: |
| E3000 | 61XN | 8 MiB | 8060928 |
| E4200v1 | 4200 | 8 MiB | 8060928 |
| E1000v2 | E100 | 4 MiB | 3866624 |
| E1000v2.1 | E100 | 4 MiB | 3866624 |
| M10v2 | M010 | 4 MiB | 3866624 |

These arithmetic estimates assume a 256 KiB boot region, a 64 KiB NVRAM
reservation, 64 KiB erase blocks and no other reserved regions. They are
unverified for individual devices. Prefer the device's linux row, whose
size and erase size are hexadecimal. Do not add rootfs or JFFS2 to linux.

The catalogue lives in mips-layouts.json. Check the header code against
release/src/router/rc/mtd.c and the partition calculation in
release/src-rt/linux/linux-2.6/arch/mips/brcm-boards/bcm947xx/setup.c
before adding models. Only the standard HDR0 layout and 32-byte Linksys
code headers with U2ND are supported. Raw TRX files contain no model
check here. The selected model's code is required for wrapped files.

## Read the result

- headroom is linux bytes minus declared TRX bytes. The external wrapper
  and trailing bytes are reported separately and excluded from this budget.
- rounded is the TRX length rounded up to the device's erase size.
  blocks_free counts whole remaining blocks. LAST BLOCK can still leave
  some room inside the final block. It says nothing about preserving JFFS2.
- Exit 0 means the supplied size and margin checks passed. OVER or LOW SPACE
  returns 1. Invalid input returns 2, including in a mixed batch.
- --min-free uses headroom in bytes. Its default is zero.

No CRC, payload, bootloader, OEM upload, recovery, NAND or hardware
compatibility checks are performed. A size result alone cannot establish
that flashing is safe.
