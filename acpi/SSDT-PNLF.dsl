// Backlight device for AppleBacklight, below this laptop's GPU. RmbPanel660M.kext holds the matching
// panel table: its key is F<_UID>T<EDID product ID>, so _UID 10 gives F10T0000.
DefinitionBlock ("", "SSDT", 2, "ADVAN", "PNLF", 0x00000000)
{
    External (_SB_.PCI0.GP17.VGA_, DeviceObj)

    Scope (\_SB.PCI0.GP17.VGA)
    {
        Device (PNLF)
        {
            Name (_HID, EisaId ("APP0002"))
            Name (_CID, "backlight")
            Name (_UID, 10)

            Method (_STA, 0, NotSerialized)
            {
                If (_OSI ("Darwin"))
                {
                    Return (0x0B)
                }

                Return (Zero)
            }
        }
    }
}
