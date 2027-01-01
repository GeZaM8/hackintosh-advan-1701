# AGENTS.md

Guidance for AI coding agents, and for people, working in this repository. `CLAUDE.md` imports this file.

Hackintosh project for an ADVAN 1701 laptop (Ryzen 5 6600H, Radeon 660M). The goal is macOS Tahoe 26.7
build 25G229 with Metal through `660m-Metal`; Sequoia is a stepping stone. Read `README.md` for
hardware, status, setup and the reason behind each laptop-specific setting.

## Layout

In this repo: `build.py` generates `EFI/`; `acpi/*.dsl` are the SSDT sources.

Next to this repo, in its parent folder, and not uploaded:

- `OpenCore-1.0.8-RELEASE/`: upstream release; `build.py` reads it.
- `660m-Metal/`: upstream clone of the GPU kext. Do not edit it; `build.py` reads the built kexts from its `dist/`.
- `Evidences/<n>/`: photos and videos of boot attempt n, highest number is newest. `Evidences/Log/`: OpenCore logs.

## Commands

Run from the repo root:

```sh
(cd acpi && iasl SSDT-HPET.dsl)     # after editing a .dsl; build.py copies the .aml
python3 -I build.py                 # regenerates EFI/ from scratch
../OpenCore-1.0.8-RELEASE/Utilities/ocvalidate/ocvalidate.linux EFI/OC/config.plist
```

There are no tests: `ocvalidate` checks only the config format, and the real test is the user booting the laptop.

## Rules

- Change `build.py`, never `EFI/OC/config.plist`: every build deletes and recreates `EFI/`.
- While debugging a boot, make one change per attempt, validate it, and commit it on its own.
- `EFI/`, `smbios.json` and `acpi/DSDT.*` hold serial numbers or firmware dumps. Never commit or print them.
- The user runs `sudo` commands themself, in fish (`set VAR value`, no `VAR=value`). Give absolute paths.
- After copying to the flash drive, remount it before comparing: a copy has been silently corrupted before.
- `nvme0` and `nvme1` swap between boots. Identify disks by model, size or `/dev/disk/by-*`, never by name alone.
- One SSD holds Windows, the other Arch. Get explicit confirmation before anything that writes to a partition
  table or erases a partition.

## Boot debugging

- The OpenCore log always ends at `EXITBS:START`, whether the boot worked or not. Kernel messages exist only in
  the photos. Use the log to confirm which config was booted (`MBA:OUT` shows the boot-args).
- Logs are padded with NUL bytes: `tr -d '\0\r' < file | grep -a ...`.
- `DEBUG_BUILD = True` in `build.py` switches to the DEBUG OpenCore, which logs patch and kext injection results.
- `AirportMtkWlan.kext` is the Sequoia build, limited to kernels 24.2 to 24.99. Tahoe needs its own build.
