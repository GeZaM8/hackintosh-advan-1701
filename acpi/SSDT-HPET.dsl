DefinitionBlock ("", "SSDT", 2, "ADVN", "Hpet", 0)
{
    External (\HPET, DeviceObj)
    External (\HPET.XCRS, MethodObj)
    External (\HPET.XSTA, MethodObj)

    Name (\HPET.BUFX, ResourceTemplate ()
    {
        IRQNoFlags () {0, 8, 11}
        Memory32Fixed (ReadWrite, 0xFED00000, 0x00000400)
    })

    Method (\HPET._CRS, 0, NotSerialized)
    {
        If (_OSI ("Darwin")) { Return (\HPET.BUFX) }
        Return (\HPET.XCRS ())
    }

    // The DSDT reports HPET as not enabled (0x01) to any OS older than Windows 2012.
    Method (\HPET._STA, 0, NotSerialized)
    {
        If (_OSI ("Darwin")) { Return (0x0F) }
        Return (\HPET.XSTA ())
    }
}
