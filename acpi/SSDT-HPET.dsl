DefinitionBlock ("", "SSDT", 2, "ADVN", "Hpet", 0)
{
    External (\HPET, DeviceObj)
    External (\HPET.XCRS, MethodObj)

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
}
