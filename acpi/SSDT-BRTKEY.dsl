// Brightness keys. The EC reports them through _Q05 (down) and _Q06 (up), which only notify the LCD
// device; macOS ignores that. On macOS, send them to the PS/2 keyboard instead: VoodooPS2Keyboard
// reads 0x04xx as "press and release scancode e0 xx", and maps e0 05/e0 06 to brightness down/up.
// Needs the _Q05 to XQ05 and _Q06 to XQ06 patches in build.py.
DefinitionBlock ("", "SSDT", 2, "ADVAN", "BRTKEY", 0x00000000)
{
    External (_SB_.PCI0.SBRG.EC0_, DeviceObj)
    External (_SB_.PCI0.SBRG.EC0_.XQ05, MethodObj)
    External (_SB_.PCI0.SBRG.EC0_.XQ06, MethodObj)
    External (_SB_.PCI0.SBRG.PS2K, DeviceObj)

    Scope (\_SB.PCI0.SBRG.EC0)
    {
        Method (_Q05, 0, NotSerialized)
        {
            If (_OSI ("Darwin"))
            {
                Notify (\_SB.PCI0.SBRG.PS2K, 0x0405)
            }
            Else
            {
                XQ05 ()
            }
        }

        Method (_Q06, 0, NotSerialized)
        {
            If (_OSI ("Darwin"))
            {
                Notify (\_SB.PCI0.SBRG.PS2K, 0x0406)
            }
            Else
            {
                XQ06 ()
            }
        }
    }
}
