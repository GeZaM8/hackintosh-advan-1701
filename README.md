# Hackintosh ADVAN WorkPlus 1701 (Ryzen 5 6600H, Radeon 660M)

A script that builds the OpenCore 1.0.8 `EFI` folder for the ADVAN 1701 laptop.
The goal is macOS Tahoe 26.7 (build 25G229) with Metal acceleration through
[660m-Metal](https://github.com/rthh21/660m-Metal). Sequoia is a stepping stone,
used to download the installer for that version.

## Status

As of 31 December 2026:

| Part | Status |
|---|---|
| Sequoia Recovery (kernel 24.4.0) | Works |
| Keyboard, touchpad | Work (touchpad in polling mode) |
| MT7922 Wi-Fi | Works on Sequoia and Tahoe |
| Tahoe 26.7 on the SSD | Installed |
| GPU acceleration | The panel lights up, but the 3D engine hangs when WindowServer starts drawing (black screen). The L2 TLB bypass of shader array 0 is in place, not tested |
| Audio, Bluetooth, sleep | Not started |
| USB port map | Not done, still `UTBDefault` |

## Hardware

| Component | Detail |
|---|---|
| CPU | AMD Ryzen 5 6600H, 6 cores / 12 threads |
| GPU | Radeon 660M, `1002:1681` rev 03, subsystem `1e50:8018`, VBIOS `113-REMBRANDT-X37` |
| Wi-Fi | MediaTek MT7922, `14c3:0616` |
| Touchpad | I2C HID, `093A:0255`, at `\_SB.I2CA.TPDD` |
| Audio | Conexant SN6140 |
| BIOS | 6.03 |

`lspci` calls this GPU "Radeon 680M" because both share the same ID.

## Repo contents

| Path | Contents |
|---|---|
| `build.py` | Builds `EFI/` from scratch, including `config.plist` |
| `acpi/*.dsl` | SSDT sources for this laptop |

Not committed:

- `EFI/`: build output, contains serial numbers.
- `smbios.json`: iMac20,1 serials, generated once and then reused. **Do not share it.**
- `downloads/`, `com.apple.recovery.boot/`: downloaded files.
- `acpi/DSDT.*`, `*.aml`: firmware dump and compiled tables.

## Building the EFI

Requires `python`, `curl`, `bsdtar` and `iasl` (package `acpica`).
`OpenCore-1.0.8-RELEASE/` must sit next to this repo's folder.

### 1. Download the ingredients (once)

Save this as a script and run it with `bash` from the repo folder. The syntax does
not work directly in fish.

```bash
set -e
mkdir -p downloads/mtk && cd downloads
gh=https://github.com
for u in \
  acidanthera/Lilu/releases/download/1.7.2/Lilu-1.7.2-RELEASE.zip \
  acidanthera/VirtualSMC/releases/download/1.3.8/VirtualSMC-1.3.8-RELEASE.zip \
  acidanthera/RestrictEvents/releases/download/1.1.6/RestrictEvents-1.1.6-RELEASE.zip \
  acidanthera/VoodooPS2/releases/download/2.3.7/VoodooPS2Controller-2.3.7-RELEASE.zip \
  averycblack/ECEnabler/releases/download/1.0.6/ECEnabler-1.0.6-RELEASE.zip \
  VoodooI2C/VoodooI2C/releases/download/v2.9.1/VoodooI2C-2.9.1-RELEASE.zip \
  naveenkrdy/AmdTscSync/releases/download/2.0.0/AmdTscSync-2.0.0-RELEASE.zip \
  USBToolBox/kext/releases/download/1.2.0/USBToolBox-1.2.0-RELEASE.zip \
  trulyspinach/SMCAMDProcessor/releases/download/0.7.2f1/AMDRyzenCPUPowerManagement.kext.zip \
  trulyspinach/SMCAMDProcessor/releases/download/0.7.2f1/SMCAMDProcessor.kext.zip
do curl -fsSLO "$gh/$u"; done
curl -fsSL -o mce.zip "$gh/acidanthera/bugtracker/files/3703498/AppleMCEReporterDisabler.kext.zip"
for z in *.zip; do mkdir -p "x/${z%.zip}"; bsdtar -xf "$z" -C "x/${z%.zip}"; done

raw=https://raw.githubusercontent.com
curl -fsSL -o patches.plist "$raw/AMD-OSX/AMD_Vanilla/master/patches.plist"
curl -fsSL -o HfsPlus.efi "$raw/acidanthera/OcBinaryData/master/Drivers/HfsPlus.efi"

cd mtk
curl -fsSLO "$gh/Arxusion/AirportMtkWlan/releases/download/v2.4.8/AirportMtkWlan-Sequoia-WiFi-v2.4.8.zip"
bsdtar -xf AirportMtkWlan-Sequoia-WiFi-v2.4.8.zip

mkdir -p ../mtk-tahoe && cd ../mtk-tahoe
curl -fsSLO "$gh/Arxusion/AirportMtkWlan/releases/download/v2.4.8/AirportMtkWlan-Tahoe-WiFi-v2.4.8.zip"
bsdtar -xf AirportMtkWlan-Tahoe-WiFi-v2.4.8.zip
```

`patches.plist` and `HfsPlus.efi` come from a `master` branch, so their contents can
change at any time.

### 2. Compile the SSDTs

Repeat this whenever a `.dsl` file changes.

```sh
cd acpi && iasl SSDT-*.dsl
```

The 12 "Legacy Processor() keyword" warnings from `SSDT-PLUG-ALT` are expected.

### 3. Build and validate

```sh
python3 -I build.py
../OpenCore-1.0.8-RELEASE/Utilities/ocvalidate/ocvalidate.linux EFI/OC/config.plist
```

`build.py` deletes and recreates `EFI/`, so change `build.py`, not `config.plist`
itself.

## Copying to the flash drive

The flash drive is GPT with one FAT32 partition labelled `OPENCORE`, holding `EFI/` and
`com.apple.recovery.boot/`. Download Sequoia Recovery from
`OpenCore-1.0.8-RELEASE/Utilities/macrecovery`:

```sh
python3 ./macrecovery.py -b Mac-7BA5B2D9E42DDD94 -m 00000000000000000 download
```

To update `EFI` (fish, from the repo folder):

```fish
set SRC (pwd)/EFI
set F /dev/disk/by-label/OPENCORE

sudo mount $F /mnt && sudo rm -rf /mnt/EFI && sudo cp -r $SRC /mnt/
sudo umount /mnt
sudo mount $F /mnt
diff -r $SRC /mnt/EFI && echo MATCH
sudo umount /mnt
```

Remounting before the `diff` is deliberate: a recovery copy was once corrupted on the
flash drive, and that only shows when the files are read back from the drive itself.

## Settings specific to this laptop

| Symptom | Setting |
|---|---|
| `EXITBS:START`, then `Boot failed - Aborted` | The log says `MAT support is 0`. `EnableWriteUnprotector` on; `RebuildAppleMemoryMap` and `SyncRuntimePermissions` off |
| Stuck at `EXITBS:START` | `DevirtualiseMmio` on, with `MmioWhitelist` |
| `HPET: map device registers failed` | The DSDT reports the HPET as disabled to macOS. `SSDT-HPET` replaces `_STA` and `_CRS` |
| Freeze around `AMDI0010 Starting` or `RTC` | Boot-arg `-vi2c-force-polling`, and `npci=0x3000` replaced |
| Freeze at `PCI configuration begin` | `npci` removed. The firmware already places BARs above 4 GB |

For the freezes, the last two settings were changed close together, so their individual
effects have not been separated. Three of the `MmioWhitelist` addresses come from a
[ThinkBook 14+ config](https://github.com/CarlShen114514/Thinkbook-14p-2023-hackintosh);
`0xE0000000` comes from this laptop's own MMIO list.

The reason for each change is in `git log -p`. Commits up to `354606a` were reconstructed
after the experiments were done.

## Debugging a failed boot

- The OpenCore log (`opencore-*.txt` on the flash drive) **always** ends at
  `EXITBS:START`. After that, kernel messages appear only on screen, so take a photo of it.
- For a full log, extract `OpenCore-1.0.8-DEBUG.zip` to `downloads/oc-debug/`
  and set `DEBUG_BUILD = True` in `build.py`.
- `DMG has been altered` means the recovery files on the flash drive are corrupted. Copy them again.
- If you suspect the Wi-Fi driver, add the boot-arg `-mtkwlanoff`.

## Warnings

- The names `nvme0` and `nvme1` can swap between boots. Identify disks by model and
  size.
- Two Wi-Fi kexts are installed: `AirportMtkWlan.kext` for Sequoia (kernels 24.2–24.99) and
  `AirportMtkWlan-Tahoe.kext` for Tahoe (kernel 25.x). Do not mix them up.

## Next steps

1. Finish installing Sequoia. At every restart, boot from the flash drive and choose
   `macOS Installer`.
2. In Sequoia, download the right installer:
   `softwareupdate --fetch-full-installer --full-installer-version 26.7`
3. Install 26.7 (the Tahoe Wi-Fi kext is already in the EFI). `sw_vers -buildVersion`
   must print `25G229`. Turn off automatic updates.
4. Build the 660m-Metal kext yourself. The ready-made kext only accepts the Lenovo subsystem
   `17aa:3b1e`, while this laptop is `1e50:8018`.
5. Move `EFI` to the SSD, map the USB ports, then work on audio and Bluetooth.
