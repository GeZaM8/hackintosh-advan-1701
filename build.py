#!/usr/bin/env python3
"""Assemble EFI/ for the first (unaccelerated) install: AMD Ryzen 5 6600H laptop.

Deletes and recreates EFI-build/EFI. New SMBIOS serials are generated only once
and kept in smbios.json.
"""
import hashlib
import json
import os
import plistlib
import secrets
import shutil
import subprocess
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OC_REL = ROOT.parent / "OpenCore-1.0.8-RELEASE"
DL = ROOT / "downloads"
X = DL / "x"
EFI = ROOT / "EFI"
OC = EFI / "OC"
CORES = 6

shutil.rmtree(EFI, ignore_errors=True)
for d in ("BOOT", "OC/ACPI", "OC/Drivers", "OC/Kexts", "OC/Tools", "OC/Resources"):
    (EFI / d).mkdir(parents=True)

# RELEASE build of OpenCore; set to True for the DEBUG build when troubleshooting.
DEBUG_BUILD = False
src = DL / "oc-debug/X64/EFI" if DEBUG_BUILD else OC_REL / "X64/EFI"
shutil.copy(src / "BOOT/BOOTx64.efi", EFI / "BOOT")
shutil.copy(src / "OC/OpenCore.efi", OC)
for name in ("OpenRuntime.efi", "ResetNvramEntry.efi"):
    shutil.copy(src / "OC/Drivers" / name, OC / "Drivers")
shutil.copy(DL / "HfsPlus.efi", OC / "Drivers")

vsmc = "VirtualSMC-1.3.8-RELEASE/Kexts"
i2c = "VoodooI2C-2.9.1-RELEASE"
usb = "USBToolBox-1.2.0-RELEASE"
# VoodooI2C froze the boot at "AMDI0010 Starting" in interrupt mode; -vi2c-force-polling is set below.
kexts = [
    "Lilu-1.7.2-RELEASE/Lilu.kext",
    f"{vsmc}/VirtualSMC.kext",
    f"{vsmc}/SMCBatteryManager.kext",
    "ECEnabler-1.0.6-RELEASE/ECEnabler.kext",
    "AmdTscSync-2.0.0-RELEASE/AmdTscSync.kext",
    "RestrictEvents-1.1.6-RELEASE/RestrictEvents.kext",
    "mce/AppleMCEReporterDisabler.kext",
    "AMDRyzenCPUPowerManagement.kext/AMDRyzenCPUPowerManagement.kext",
    "SMCAMDProcessor.kext/SMCAMDProcessor.kext",
    f"{usb}/USBToolBox.kext",
    "VoodooPS2Controller-2.3.7-RELEASE/VoodooPS2Controller.kext",
    f"{i2c}/VoodooI2C.kext",
    f"{i2c}/VoodooI2CHID.kext",
    # MT7922 Wi-Fi: github.com/Arxusion/AirportMtkWlan v2.4.8, Wi-Fi-only builds.
    "../mtk/AirportMtkWlan.kext",
    "../mtk-tahoe/AirportMtkWlan.kext",
    # MT7922 Bluetooth (USB 0e8d:c616), same project and version. Do not combine with BlueToolFixup.
    "../mtk-bt/AirportMtkBt-v2.4.8/AirportMtkBtFw.kext",
    "../mtk-bt/AirportMtkBt-v2.4.8/AirportMtkBtPatcher.kext",
    # Audio (Conexant SN6140). Tahoe has no AppleHDA and AppleALC has no layout for this codec, so
    # SimpleHDA runs its generic VoodooHDA backend (-shdavd below). Do not combine with VoodooHDA.
    "../simplehda/SimpleHDA-Tahoe-v1.0.3-RELEASE/SimpleHDA.kext",
]

# Both Wi-Fi builds share one bundle name, so the Tahoe one is renamed in EFI/.
renames = {"../mtk-tahoe/AirportMtkWlan.kext": "AirportMtkWlan-Tahoe.kext"}

# Each Wi-Fi build must only load on its own macOS: (MinKernel, MaxKernel).
# Bluetooth is limited to Tahoe because its boot-args below are for Tahoe.
kernel_range = {
    "AirportMtkWlan.kext": ("24.2.0", "24.99.99"),
    "AirportMtkWlan-Tahoe.kext": ("25.0.0", "25.99.99"),
    "AirportMtkBtFw.kext": ("25.0.0", "25.99.99"),
    "AirportMtkBtPatcher.kext": ("25.0.0", "25.99.99"),
    "SimpleHDA.kext": ("25.0.0", "25.99.99"),
}

# Plugins to load, in dependency order. Anything not listed is left out of config.plist.
plugins = {
    "VoodooPS2Controller.kext": ["VoodooPS2Keyboard.kext"],
    "VoodooI2C.kext": ["VoodooI2CServices.kext", "VoodooGPIO.kext", "VoodooInput.kext"],
}


def kext_entry(path):
    info = path / "Contents/Info.plist"
    exe = plistlib.loads(info.read_bytes()).get("CFBundleExecutable")
    has_exe = exe and (path / "Contents/MacOS" / exe).is_file()
    return {
        "Arch": "x86_64",
        "BundlePath": str(path.relative_to(OC / "Kexts")),
        "Comment": path.name,
        "Enabled": True,
        "ExecutablePath": f"Contents/MacOS/{exe}" if has_exe else "",
        "MaxKernel": "",
        "MinKernel": "",
        "PlistPath": "Contents/Info.plist",
    }


entries = []
for rel in kexts:
    dest = OC / "Kexts" / renames.get(rel, Path(rel).name)
    shutil.copytree(X / rel, dest)
    subs = [kext_entry(dest / "Contents/PlugIns" / p) for p in plugins.get(dest.name, [])]
    # VoodooPS2Keyboard depends on its parent; VoodooI2C depends on its plugins.
    parent = kext_entry(dest)
    entries += [parent] + subs if dest.name == "VoodooPS2Controller.kext" else subs + [parent]

for entry in entries:
    if entry["BundlePath"] in kernel_range:
        entry["MinKernel"], entry["MaxKernel"] = kernel_range[entry["BundlePath"]]

# USB port map, read from Linux (sysfs) and the _UPC/_ADR values in the DSDT. Port numbers count
# USB 2 and USB 3 ports together, as in xHCI. Connector types: 0 = USB 2 Type-A, 3 = USB 3 Type-A,
# 9 = Type-C with switch, 255 = internal. XHC0 ports 1, 2, 5 and 6 are not wired and are left out.
usb_map = {
    "XHC0": ("0x161d1022", {"HS03": (3, 0), "HS04": (4, 255)}),  # HS04: camera
    "XHC1": ("0x161e1022", {"HS01": (1, 3), "HS02": (2, 3), "HS03": (3, 255),  # HS03: Bluetooth
                            "SS01": (4, 3), "SS02": (5, 3)}),
    "XHC2": ("0x161f1022", {"HS01": (1, 255)}),  # internal hub with the fingerprint reader
    "XHC3": ("0x15d61022", {"HS01": (1, 9), "SS01": (2, 9)}),
    "XHC4": ("0x15d71022", {"HS01": (1, 9), "SS01": (2, 9)}),
}


def build_usb_map(dest):
    """Write the codeless UTBMap.kext that USBToolBox.kext reads, based on its UTBDefault.kext."""
    info = plistlib.loads((X / usb / "UTBDefault.kext/Contents/Info.plist").read_bytes())
    info["CFBundleIdentifier"] = "com.dhinakg.USBToolBox.map"
    info["IOKitPersonalities"] = {
        name: {
            "CFBundleIdentifier": "com.dhinakg.USBToolBox.kext",
            "IOClass": "USBToolBox",
            "IOMatchCategory": "USBToolBox",
            "IOPCIPrimaryMatch": pci_id,
            "IOProviderClass": "IOPCIDevice",
            "IOProviderMergeProperties": {
                "port-count": max(n for n, _ in ports.values()).to_bytes(4, "little"),
                "ports": {port: {"UsbConnector": kind, "port": n.to_bytes(4, "little")}
                          for port, (n, kind) in ports.items()},
            },
        }
        for name, (pci_id, ports) in usb_map.items()
    }
    (dest / "Contents").mkdir(parents=True)
    (dest / "Contents/Info.plist").write_bytes(plistlib.dumps(info))


build_usb_map(OC / "Kexts/UTBMap.kext")
toolbox = next(i for i, e in enumerate(entries) if e["BundlePath"] == "USBToolBox.kext")
entries.insert(toolbox + 1, kext_entry(OC / "Kexts/UTBMap.kext"))

# Radeon 660M acceleration (Tahoe 25G229 only). Set to False to go back to unaccelerated graphics.
GPU_KEXT = True


def build_gpu_kext(dest):
    """Copy 660m-Metal's ready-made kext and change its Lenovo constants to this laptop's.

    Same edit as step 7 of its README, made in the compiled 1.1.0 kext. The VBIOS values come from
    tools/port_vbios.py with this laptop's VFCT, --vram-mb 512 --bus-width 128. Redo them after a
    BIOS update or a change of the UMA size.
    """
    shutil.copytree(ROOT.parent / "660m-Metal/dist/Rembrandt660M.kext", dest)
    exe = dest / "Contents/MacOS/Rembrandt660M"
    code = exe.read_bytes()
    if hashlib.sha256(code).hexdigest() != "2bb77d906789b7e940140f2a7eba8acf95f572a7f169e71b79cf3fc0150a5dcb":
        raise SystemExit("Rembrandt660M is not the 1.1.0 build these edits were made for")
    # applyGcGolden copies the CU mask to GC_USER_SHADER_ARRAY_CONFIG, which changes nothing here. Use those
    # 30 bytes for what Linux (gfxhub_v2_1_utcl2_harvest) and Apple's own Rembrandt path do and the Navi 23
    # path does not: tell the GPU's L2 TLB to skip the fused-off shader array. This chip has SA0 off
    # (CC_GC_SA_UNIT_DISABLE fd01), so GCUTCL2_HARVEST_BYPASS_GROUPS = 3; with SA1 off it would be 0xc.
    cu_mirror = bytes.fromhex("bf6f220000 e83184ffff 8d48ff 83f9fe 730c bf70220000 89c6 e89d84ffff")
    utcl2_bypass = bytes.fromhex("bf58290000 be03000000 e8ac84ffff").ljust(len(cu_mirror), b"\x90")
    movabs_vram = b"\x48\xbf"  # movabs rdi, channel mask << 32 | VRAM in MB
    for old, new, count in (
        (b"\x81\x38" + (0x17AA).to_bytes(4, "little"), b"\x81\x38" + (0x1E50).to_bytes(4, "little"), 2),
        (b"\x81\x38" + (0x3B1E).to_bytes(4, "little"), b"\x81\x38" + (0x8018).to_bytes(4, "little"), 2),
        ((0x45263CE37D8098A3).to_bytes(8, "little"), (0xB4D115932CC12E27).to_bytes(8, "little"), 1),
        ((0x87FB54269C20B5E1).to_bytes(8, "little"), (0x0DB6A41C213699E5).to_bytes(8, "little"), 2),
        (movabs_vram + (0xFF00000800).to_bytes(8, "little"), movabs_vram + (0xFF00000200).to_bytes(8, "little"), 1),
        (cu_mirror, utcl2_bypass, 1),
    ):
        if code.count(old) != count:
            raise SystemExit(f"Rembrandt660M: expected {count} of {old.hex()}, found {code.count(old)}")
        code = code.replace(old, new)
    exe.write_bytes(code)


if GPU_KEXT:
    build_gpu_kext(OC / "Kexts/Rembrandt660M.kext")
    gpu = kext_entry(OC / "Kexts/Rembrandt660M.kext")
    gpu.update(MinKernel="25.6.0", MaxKernel="25.6.99")
    entries.insert(1, gpu)  # directly after Lilu

    # Brightness slider: codeless kext with a panel table. Its key is F<_UID of PNLF>T<EDID product ID>.
    # This laptop's panel (INX FHD) reports product ID 0000; the original key is for the Lenovo 82TL.
    panel = OC / "Kexts/RmbPanel660M.kext"
    shutil.copytree(ROOT.parent / "660m-Metal/dist/RmbPanel660M.kext", panel)
    info = plistlib.loads((panel / "Contents/Info.plist").read_bytes())
    tables = info["IOKitPersonalities"]["AppleIntelPanelA"]["ApplePanels"]
    tables["F10T0000"] = tables.pop("F10T0aa8")
    (panel / "Contents/Info.plist").write_bytes(plistlib.dumps(info))
    entries.append(kext_entry(panel))

cfg = plistlib.loads((OC_REL / "Docs/Sample.plist").read_bytes())
for key in [k for k in cfg if k.startswith("#")]:
    del cfg[key]

# ACPI is filled in once the SSDTs are built from this laptop's DSDT.
tables = ["SSDT-EC-USBX.aml", "SSDT-PLUG-ALT.aml", "SSDT-HPET.aml", "SSDT-PNLF.aml",
          "SSDT-BRTKEY.aml"]
for name in tables:
    shutil.copy(ROOT / "acpi" / name, OC / "ACPI")


def acpi_patch(comment, base, find, replace):
    return {"Base": base, "BaseSkip": 0, "Comment": comment, "Count": 1, "Enabled": True,
            "Find": bytes.fromhex(find), "Limit": 0, "Mask": b"", "OemTableId": bytes(8),
            "Replace": bytes.fromhex(replace), "ReplaceMask": b"", "Skip": 0,
            "TableLength": 0, "TableSignature": b"DSDT"}


cfg["ACPI"].update(
    Add=[{"Comment": n, "Enabled": True, "Path": n} for n in tables],
    Delete=[],
    Patch=[
        acpi_patch("HPET _STA to XSTA (needs SSDT-HPET)", "\\HPET", "5F535441", "58535441"),
        acpi_patch("HPET _CRS to XCRS (needs SSDT-HPET)", "\\HPET", "5F435253", "58435253"),
        acpi_patch("TMR remove IRQ 0", "\\_SB.PCI0.SBRG.TMR", "220100", "220000"),
        acpi_patch("RTC0 remove IRQ 8", "\\_SB.PCI0.SBRG.RTC0", "220001", "220000"),
        acpi_patch("EC0 _Q05 to XQ05 (needs SSDT-BRTKEY)", "\\_SB.PCI0.SBRG.EC0", "5F513035", "58513035"),
        acpi_patch("EC0 _Q06 to XQ06 (needs SSDT-BRTKEY)", "\\_SB.PCI0.SBRG.EC0", "5F513036", "58513036"),
    ],
)

booter = cfg["Booter"]
# Firmware MMIO regions kept mapped, taken from a Rembrandt laptop config
# (CarlShen114514/Thinkbook-14p-2023-hackintosh); not verified on this ADVAN.
booter.update(MmioWhitelist=[
    {"Address": a, "Comment": c, "Enabled": True} for a, c in (
        (0xFF000000, "AMD laptop firmware MMIO"),
        (0xFED80000, "AMD FCH ACPI/PMIO/SMI MMIO"),
        (0xC0200000, "Firmware runtime MMIO"),
        (0xE0000000, "PCIe ECAM (seen in this laptop's MMIO list)"))], Patch=[])
# This firmware has no Memory Attribute Table ("MAT support is 0" in the OpenCore log):
# EnableWriteUnprotector on, RebuildAppleMemoryMap and SyncRuntimePermissions off.
on = {"AvoidRuntimeDefrag", "EnableSafeModeSlide", "ProvideCustomSlide",
      "EnableWriteUnprotector", "SetupVirtualMap", "DevirtualiseMmio"}
for key, value in booter["Quirks"].items():
    if isinstance(value, bool):
        booter["Quirks"][key] = key in on
booter["Quirks"]["ProvideMaxSlide"] = 128

cfg["DeviceProperties"] = {"Add": {}, "Delete": {}}
if GPU_KEXT:
    # From the 660m-Metal README, step 8.5. The path is the same on this laptop (04:00.0 below 00:08.1).
    cfg["DeviceProperties"]["Add"]["PciRoot(0x0)/Pci(0x8,0x1)/Pci(0x0,0x0)"] = {
        "device-id": bytes.fromhex("FF730000"),
        "compatible": "pci1002,73ff",
        "model": "AMD Radeon 660M",
        "LoadAccelerator": True,
        "LoadController": True,
        "LoadHWServices": True,
        "CFG_USE_AGDC": bytes(8),
        "CFG_NO_BOOT_PWDN": bytes.fromhex("0100000000000000"),
        "AAPL,iokit-ignore-ndrv": bytes.fromhex("01000000"),
    }

patches = plistlib.loads((DL / "patches.plist").read_bytes())["Kernel"]["Patch"]
for p in patches:
    if "cpuid_cores_per_package" in p["Comment"]:
        replace = bytearray(p["Replace"])
        replace[1] = CORES
        p["Replace"] = bytes(replace)


def extra(comment, find, replace, count, lo, hi, mask="", rmask=""):
    return {
        "Arch": "x86_64", "Base": "", "Comment": comment, "Count": count,
        "Enabled": True, "Find": bytes.fromhex(find), "Identifier": "kernel",
        "Limit": 0, "Mask": bytes.fromhex(mask), "MaxKernel": hi, "MinKernel": lo,
        "Replace": bytes.fromhex(replace), "ReplaceMask": bytes.fromhex(rmask), "Skip": 0,
    }


# From the 660m-Metal README, "EFI reference".
readme = [
    extra("thread_quantum_expire, thread_unblock, thread_invoke (Visual)",
          "48000000020000480000580000000F0000000000", "0000000000000000000000000000669066906690",
          3, "21.0.0", "25.99.99",
          "FF00000FFFFFFFFF0000FF000000FF0000000000", "0000000000000000000000000000FFFFFFFFFFFF"),
    extra("thread_invoke, thread_dispatch, up to 26.3 (Visual)",
          "480000800400000F0000000000", "00000000000000669066906690", 2, "21.0.0", "25.3.99",
          "480000F0FFFFFFFF0000000000", "00000000000000FFFFFFFFFFFF"),
    extra("thread_invoke, thread_dispatch, 26.4 and newer (laobamac)",
          "480000900400000F0000000000", "00000000000000669066906690", 2, "25.4.0", "25.99.99",
          "480000F0FFFFFFFF0000000000", "00000000000000FFFFFFFFFFFF"),
    extra("fq_codel dequeue, 25G229 kernel only (rmb)",
          "4D89C14929C97274488B46200FB6", "4D89C14929C97252488B46200FB6", 1, "25.0.0", "25.99.99"),
]
# Where AMD_Vanilla has the same patch, keep it but take the README's kernel range. Without the
# 25.3.99 limit, the thread_invoke patch overwrites unrelated functions in 25G229.
known = {(p["Find"], p["Mask"]): p for p in patches}
added = []
for p in readme:
    vanilla = known.get((p["Find"], p["Mask"]))
    if vanilla:
        vanilla.update(MinKernel=p["MinKernel"], MaxKernel=p["MaxKernel"])
    else:
        added.append(p)

# CaseySJ's "Disable 10 bit tags" patch finds nothing in 25G229. Same goal for the new code:
# always skip the block that enables them (jae -> jmp). The MT7922 cannot answer 10-bit tags.
tag10 = extra("probeBusGated, disable 10 bit tags, 25G229",
              "0FBAE311734A488B4178", "0FBAE311EB4A488B4178", 1, "25.6.0", "25.99.99")
tag10.update(Identifier="com.apple.iokit.IOPCIFamily",
             Base="__ZN11IOPCIBridge13probeBusGatedEP14probeBusParams")
added.append(tag10)
kernel = cfg["Kernel"]
kernel.update(Add=entries, Block=[], Force=[], Patch=patches + added)
for key, value in kernel["Quirks"].items():
    if isinstance(value, bool):
        kernel["Quirks"][key] = key in {
            "DisableIoMapper", "DisableLinkeditJettison", "DisableRtcChecksum",
            "PanicNoKextDump", "PowerTimeoutKernelPanic", "ProvideCurrentCpuInfo"}
kernel["Emulate"]["DummyPowerManagement"] = True

misc = cfg["Misc"]
misc.update(BlessOverride=[], Entries=[], Tools=[])
misc["Boot"].update(ShowPicker=True, HideAuxiliary=False, Timeout=10)
misc["Debug"].update(AppleDebug=True, ApplePanic=True, DisableWatchDog=True, Target=67, DisplayLevel=2147483714, SysReport=False)
misc["Security"].update(AllowSetDefault=True, ScanPolicy=0, SecureBootModel="Disabled", Vault="Optional")

guid = "7C436110-AB2A-4BBB-A880-FE41995C9F82"
nvram = cfg["NVRAM"]["Add"][guid]
nvram["boot-args"] = "-v keepsyms=1 debug=0x100 -lilubetaall revblock=cpum -vi2c-force-polling"
if GPU_KEXT:
    # rmbvtrim: free VRAM to keep, in MB. The default of 512 is all the VRAM this laptop has.
    nvram["boot-args"] += " -rmbumd rmbvtrim=64"
# Bluetooth settings from the AirportMtkWlan README (Tahoe).
nvram["boot-args"] += " bt_pcie_srs=1 bt-transport-override=0"
# SimpleHDA: use the generic backend, which needs no layout-id.
nvram["boot-args"] += " -shdavd"
nvram["bluetoothInternalControllerInfo"] = bytes(14)
nvram["bluetoothExternalDongleFailed"] = bytes(1)
nvram["prev-lang:kbd"] = "en-US:0"
delete = cfg["NVRAM"]["Delete"].setdefault(guid, [])
for key in ("boot-args", "bluetoothInternalControllerInfo", "bluetoothExternalDongleFailed"):
    if key not in delete:
        delete.append(key)

saved = ROOT / "smbios.json"
if saved.exists():
    smbios = json.loads(saved.read_text())
else:
    tool = OC_REL / "Utilities/macserial/macserial.linux"
    os.chmod(tool, 0o755)
    out = subprocess.run([tool, "-m", "iMac20,1", "-n", "1"], check=True,
                         capture_output=True, text=True).stdout
    serial, mlb = (s.strip() for s in out.strip().split("|"))
    smbios = {"SystemSerialNumber": serial, "MLB": mlb,
              "SystemUUID": str(uuid.uuid4()).upper(), "ROM": secrets.token_hex(6)}
    saved.write_text(json.dumps(smbios, indent=2))

pi = cfg["PlatformInfo"]
pi["Generic"].update(SystemProductName="iMac20,1", SystemSerialNumber=smbios["SystemSerialNumber"],
                     MLB=smbios["MLB"], SystemUUID=smbios["SystemUUID"],
                     ROM=bytes.fromhex(smbios["ROM"]))
pi["UpdateSMBIOSMode"] = "Custom"
kernel["Quirks"]["CustomSMBIOSGuid"] = True

uefi = cfg["UEFI"]
uefi["Drivers"] = [
    {"Arguments": "", "Comment": n, "Enabled": True, "HideVerbose": False, "LoadEarly": False, "Path": n}
    for n in ("HfsPlus.efi", "OpenRuntime.efi", "ResetNvramEntry.efi")
]
uefi["ReservedMemory"] = []

(OC / "config.plist").write_bytes(plistlib.dumps(cfg, sort_keys=False))
print(f"kext entries: {len(entries)}, kernel patches: {len(patches)} AMD_Vanilla + {len(added)} extra")
